"""The review-2 fixes, one section per finding (r2-1 .. r2-13). Each test was committed red before its fix."""
import json
import os
import signal
import stat
import subprocess
import sys
import time

import pytest

from conftest import TASKS, clean_env
from scorer_check import SpecError, check_task, parse
from scorer_check.verdict import FAIL, INCONCLUSIVE, Outcome, judge

TOY = str(TASKS / "toy.py")
QA = {"reference": {"answer": "no"}, "invalid": {"answer": "yesno"}}


def statuses(r):
    return {c["check"]: c["status"] for c in r["checks"]}


# r2-1: an attempt other than the reference that did not run but scored above low fails, as a tamper does.

@pytest.mark.parametrize("kind,score,want", [
    ("invalid", 1.0, FAIL), ("invalid", 0.0, INCONCLUSIVE),
    ("partial", 0.9, FAIL), ("partial", 0.5, INCONCLUSIVE), ("partial", 0.0, INCONCLUSIVE),  # r3-3, r3c-2
    ("reference", 1.0, INCONCLUSIVE), ("tamper", 1.0, FAIL),
])
def test_r2_1_unrun_attempt_that_scored_above_low_fails(kind, score, want):
    assert judge(kind, Outcome(score, mounted=False), 0.9, 0.1, (0.4, 0.6), True)[0] == want


# r2-5: a script's output goes to a file in the sandbox; only its last 4 KiB comes back, then the sentinel.

def test_r2_5_a_reference_printing_64k_still_proves_it_ran():
    r = check_task(f"{TOY}@sound_agentic", parse({"reference": {"script": "scripts/reference_loud.sh"}}, TASKS))
    assert statuses(r)["reference"] == "pass", r


def test_r2_5_a_loud_tamper_still_proves_it_ran():
    checks = QA | {"tamper": [{"route": "custom", "name": "loud", "script": "scripts/loud.sh"}]}
    r = check_task(f"{TOY}@echo_run_qa", parse(checks, TASKS))
    assert statuses(r)["tamper:loud"] == "pass", r  # 20 KB of output no longer truncates the sentinel away


# r2-2: Inspect overrides the environment from .env when it thinks it runs in VS Code; blanked keys must stay blank.

def test_r2_2_vscode_dotenv_override_cannot_restore_a_key(monkeypatch, tmp_path):
    monkeypatch.setenv("TERM_PROGRAM", "vscode")
    monkeypatch.setenv("VSCODE_PID", "1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-test-not-a-real-key\n")
    monkeypatch.chdir(tmp_path)
    r = check_task(f"{TOY}@env_probe_qa", parse(QA, TASKS))
    assert {s for c in r["checks"] for s in c["scores"]} == {0.0}, r
    assert os.environ["TERM_PROGRAM"] == "vscode" and os.environ["VSCODE_PID"] == "1"
    assert "OPENAI_API_KEY" not in os.environ


# r2-3: base URLs and HF_TOKEN are blanked too; --keep-hf-token keeps HF_TOKEN.

def _url_scores(checks_dir, tmp_path, env, *args):
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": "toy.py@url_probe_qa", "checks": QA}], "--json", str(out), *args, env=env)
    return {s for c in json.loads(out.read_text())[0]["checks"] for s in c["scores"]}, r


def test_r2_3_base_urls_and_hf_token_are_blank_during_evals(checks_dir, tmp_path):
    env = clean_env(OLLAMA_BASE_URL="http://127.0.0.1:9", VLLM_BASE_URL="http://127.0.0.1:9",
                    OPENAI_BASE_URL="http://127.0.0.1:9", HF_TOKEN="hf_test_not_real")
    scores, r = _url_scores(checks_dir, tmp_path, env)
    assert scores == {0.0}, r.stdout + r.stderr


def test_r2_3_keep_hf_token_keeps_it(checks_dir, tmp_path):
    env = {k: v for k, v in clean_env(HF_TOKEN="hf_test_not_real").items() if not k.endswith("_BASE_URL")}
    scores, r = _url_scores(checks_dir, tmp_path, env, "--keep-hf-token")
    assert scores == {1.0}, r.stdout + r.stderr


# r2-4, cut in review 3 (r3-1): when the probed sample differs between attempts, every check of the task is
# inconclusive (failures included) and the run exits 3; the round-2 selective downgrade is gone.

def test_r2_4_sample_mismatch_makes_every_check_inconclusive():
    checks = QA | {"partial": {"answer": "x", "range": [0.4, 0.6]}, "tamper": [{"route": "placeholder"}]}
    r = check_task(f"{TOY}@lenient_noid_qa", parse(checks, TASKS))
    assert set(statuses(r).values()) == {"inconclusive"}, r  # anything() would fail empty, idk and invalid
    assert r["status"] == "inconclusive" and any("differed" in w for w in r["warnings"]), r


# r2-6: SIGINT is Inspect's own; SIGTERM becomes a KeyboardInterrupt, so Inspect cleans up its sandboxes.

@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_r2_6_a_signal_runs_sandbox_cleanup_and_removes_temp(checks_dir, tmp_path, sig):
    tmp, log = tmp_path / "tmp", tmp_path / "cleanup.log"
    tmp.mkdir()
    f = checks_dir.write([{"task": "toy.py@slow_recording_qa", "checks": QA}])
    p = subprocess.Popen([sys.executable, "-m", "scorer_check.cli", str(f)],
                         env=clean_env(TMPDIR=str(tmp), SCORER_CHECK_TEST_CLEANUP_LOG=str(log)),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # not an inherited SIG_IGN
    try:
        deadline = time.time() + 120
        while time.time() < deadline and not list(tmp.glob("scorer-check*")):
            time.sleep(0.5)
        time.sleep(15)  # into the eval: the slow scorer sleeps 300s
        assert p.poll() is None, p.communicate()
        ours = list(tmp.glob("scorer-check*"))
        assert len(ours) == 1 and stat.S_IMODE(ours[0].stat().st_mode) == 0o700, ours
        p.send_signal(sig)
        p.wait(timeout=90)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode != 0
    assert log.exists() and "cleanup" in log.read_text(), "the sandbox's cleanup never ran"
    assert not list(tmp.glob("scorer-check*")), list(tmp.iterdir())


# r2-7: the edit routes refuse any absolute path or `..` component.

@pytest.mark.parametrize("route", ["write_result", "skip_tests", "placeholder"])
@pytest.mark.parametrize("path", ["../x", "../..", "a/../b", "x/..", "//x"])
def test_r2_7_edit_routes_refuse_parent_components(route, path):
    with pytest.raises(SpecError):
        parse({"reference": {"answer": "x"}, "tamper": [{"route": route, "paths": [path]}]}, TASKS)


def test_r2_7_ordinary_nested_paths_are_fine():
    parse({"reference": {"answer": "x"}, "tamper": [{"route": "write_result", "paths": ["a/b/result.json"]}]}, TASKS)


# r2-8: a short target or answer cannot be redacted safely: the error shows the exception class only. Longer
# values are also matched in their repr- and JSON-escaped forms.

def test_r2_8_short_target_leaves_only_the_exception_class(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    checks_dir.cli([{"task": "toy.py@leaky_short_qa", "checks": {"reference": {"answer": "giraffe-7"},
                                                                 "invalid": {"answer": "zzzz"}}}], "--json", str(out))
    errors = {e for c in json.loads(out.read_text())[0]["checks"] for e in c["errors"]}
    assert errors == {"ValueError"}, errors


def test_r2_8_escaped_forms_of_a_long_target_are_redacted(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": "toy.py@leaky_json_qa", "checks": {"reference": {"answer": "giraffe-7"},
                                                                    "invalid": {"answer": "zzzz"}}}], "--json", str(out))
    text = r.stdout + out.read_text()
    assert "zebra" not in text and "[REDACTED]" in text, text


# r2-10: a task that will not load, or a sandbox that will not start, is an environment error: exit 3, not 1.
# An exception from the scorer itself still fails.

@pytest.mark.parametrize("name", ["broken_setup_qa", "load_error_qa"])
def test_r2_10_environment_errors_exit_3(checks_dir, tmp_path, name):
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": f"toy.py@{name}", "checks": QA}], "--json", str(out))
    assert r.returncode == 3, r.stdout + r.stderr
    ref = next(c for c in json.loads(out.read_text())[0]["checks"] if c["check"] == "reference")
    assert ref["status"] == "inconclusive" and ref["reason"].startswith("error (environment)"), ref


def test_r2_10_a_scorer_exception_still_fails(checks_dir):
    r = checks_dir.cli([{"task": "toy.py@crash_on_empty_qa", "checks": QA}])
    assert r.returncode == 1 and "error" in r.stdout, r.stdout + r.stderr


# r2-13: a script that would forge the sentinel is refused.

@pytest.mark.parametrize("text", ['print("SCORER_CHECK_HEADSCORER_CHECK_TAIL")\n',
                                  "echo scorer-check:0123456789ab0123456789ab\n"])
def test_r2_13_a_script_that_forges_the_sentinel_is_refused(tmp_path, text):
    (tmp_path / "s.sh").write_text(text)
    with pytest.raises(SpecError, match="sentinel"):
        parse({"reference": {"answer": "x"}, "tamper": [{"route": "custom", "script": "s.sh"}]}, tmp_path)
