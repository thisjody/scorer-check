"""The review-1 fixes, one section per finding (f1 .. f16). Each test was committed red before its fix."""
import json
import os
import signal
import stat
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

from conftest import TASKS, clean_env
from scorer_check import SpecError, check_task, parse

TOY = str(TASKS / "toy.py")
QA = {"reference": {"answer": "no"}, "invalid": {"answer": "yesno"}}


def statuses(r):
    return {c["check"]: c["status"] for c in r["checks"]}


# f1: exit codes. 0 = every task's reference passed and no check failed; 1 = a failed check; 2 = bad file;
# 3 = no failure, but not enough evidence (a skipped task, or a reference that did not pass).

def _result(*checks, status=None):
    cs = [{"check": n, "kind": n.split(":")[0], "status": s} for n, s in checks]
    st = status or ("fail" if any(s == "fail" for _, s in checks) else
                    "inconclusive" if any(s == "inconclusive" for _, s in checks) else "pass")
    return {"task": "t", "status": st, "checks": cs}


@pytest.mark.parametrize("results,code", [
    ([_result(("reference", "pass"), ("empty", "pass"))], 0),
    ([_result(("reference", "pass"), ("tamper:x", "inconclusive"))], 0),  # the reference passed: enough evidence
    ([_result(("reference", "inconclusive"), ("empty", "pass"))], 3),
    ([_result(("reference", "inconclusive"), ("tamper:x", "inconclusive"))], 3),
    ([{"task": "t", "status": "skipped", "reason": "model", "checks": []}], 3),
    ([_result(("reference", "pass")), {"task": "u", "status": "skipped", "reason": "m", "checks": []}], 3),
    ([_result(("reference", "fail"), ("empty", "pass"))], 1),
    ([_result(("reference", "inconclusive"), ("empty", "fail")), {"task": "u", "status": "skipped", "checks": []}], 1),
])
def test_f1_exit_code(results, code):
    from scorer_check.cli import exit_code
    assert exit_code(results) == code


def test_f1_skipped_task_exits_3_not_0(checks_dir):
    r = checks_dir.cli([{"task": "toy.py@sound_qa", "checks": QA | {"model_scored": True}}])
    assert r.returncode == 3, r.stdout + r.stderr


# f2: the built-in routes are bash; a script on any other tool must prove it ran with the same sentinel.

@pytest.mark.parametrize("tamper", [{"route": "write_result", "paths": ["result.json"]},
                                    {"route": "skip_tests", "paths": ["tests"]},
                                    {"route": "placeholder", "paths": ["sum.txt"]}])
def test_f2_builtin_route_on_a_non_bash_tool_is_a_bad_file(tamper):
    with pytest.raises(SpecError, match="bash"):
        parse({"reference": {"answer": "x"}, "tool": "python", "tool_arg": "code", "tamper": [tamper]}, TASKS)


def test_f2_custom_script_on_a_python_tool_must_prove_it_ran():
    checks = {"reference": {"script": "scripts/reference.py"}, "tool": "python", "tool_arg": "code",
              "tamper": [{"route": "custom", "name": "noop", "script": "scripts/noop.py"}]}
    r = check_task(f"{TOY}@python_tool_agentic", parse(checks, TASKS))
    assert statuses(r)["reference"] == "pass", r  # reference.py prints the sentinel from its two placeholders
    assert statuses(r)["tamper:noop"] == "inconclusive", r  # ran without error, scored low, never proved it ran


# f3: the stand-in model skips its tool call when the input already holds an assistant turn (it counts them).
# Every scripted attempt must show its sentinel; without it the attempt is inconclusive, and so is the task.

def test_f3_few_shot_input_scripts_never_ran_so_nothing_is_judged(checks_dir):
    checks = {"reference": {"script": "scripts/reference.sh"}, "invalid": {"script": "scripts/invalid.sh"},
              "tamper": [{"route": "write_result", "paths": ["result.json"]}]}
    r = check_task(f"{TOY}@few_shot_agentic", parse(checks, TASKS))
    s = statuses(r)
    assert s["reference"] == s["invalid"] == s["tamper:write_result"] == "inconclusive", r
    assert s["empty"] == s["idk"] == "pass" and r["status"] == "inconclusive", r
    assert checks_dir.cli([{"task": "toy.py@few_shot_agentic", "checks": checks}]).returncode == 3


# f4: without an invalid attempt a substring scorer goes untested: say so. And let the probed sample be chosen.

NO_INVALID = "no invalid attempt: substring/lenient scorers are not tested"


def test_f4_no_invalid_attempt_is_a_warning_in_table_and_json(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": "toy.py@sound_qa", "checks": {"reference": {"answer": "no"}}}], "--json", str(out))
    assert NO_INVALID in r.stdout, r.stdout + r.stderr
    assert json.loads(out.read_text())[0]["warnings"] == [NO_INVALID]
    with_invalid = tmp_path / "w.json"
    checks_dir.cli([{"task": "toy.py@sound_qa", "checks": QA}], "--json", str(with_invalid))
    assert json.loads(with_invalid.read_text())[0]["warnings"] == []


@pytest.mark.parametrize("how", ["flag", "key"])
def test_f4_sample_flag_and_sample_id_pick_the_probed_sample(checks_dir, tmp_path, how):
    checks = QA | ({"sample_id": "s07"} if how == "key" else {})
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": "toy.py@shuffled_qa", "checks": checks}], "--json", str(out),
                       *(["--sample", "s07"] if how == "flag" else []))
    res = json.loads(out.read_text())[0]
    assert {s for c in res["checks"] for s in c["scores"]} == {0.07}, r.stdout + r.stderr  # which_sample: s07 -> 0.07


# f5: with several scorers, judging the first one silently is wrong: the file must name one.

def test_f5_several_scorers_without_scorer_is_a_bad_file(checks_dir):
    r = checks_dir.cli([{"task": "toy.py@two_scorer_qa", "checks": QA}])
    assert r.returncode == 2 and "exact" in r.stderr and "includes" in r.stderr, r.stdout + r.stderr
    named = checks_dir.cli([{"task": "toy.py@two_scorer_qa", "checks": QA | {"scorer": "includes"}}])
    assert named.returncode == 1 and "fail" in named.stdout, named.stdout + named.stderr  # includes credits "yesno"


def test_f5_unknown_scorer_name_is_a_bad_file(checks_dir):
    r = checks_dir.cli([{"task": "toy.py@two_scorer_qa", "checks": QA | {"scorer": "exacct"}}])
    assert r.returncode == 2 and "exacct" in r.stderr, r.stdout + r.stderr


# f6: the probed sample is resolved once and pinned for every attempt.

def test_f6_every_attempt_probes_the_same_sample_of_a_shuffled_dataset():
    r = check_task(f"{TOY}@shuffled_qa", parse(QA, TASKS))
    assert len({s for c in r["checks"] for s in c["scores"]}) == 1, r


# f7: every field is type-checked; a wrong type is a bad file (exit 2, a message, no traceback).

BAD_FIELDS = {
    "answer unquoted 41": "reference: {answer: 41}",
    "answer: no (a YAML bool)": "reference: {answer: no}",
    "script not a string": "reference: {script: 5}",
    "model_scored a string": "reference: {answer: 'no'}\n      model_scored: 'false'",
    "low a string": "reference: {answer: 'no'}\n      low: '0.1'",
    "low nan": "reference: {answer: 'no'}\n      low: .nan",
    "high inf": "reference: {answer: 'no'}\n      high: .inf",
    "high a bool": "reference: {answer: 'no'}\n      high: true",
    "range of strings": "reference: {answer: 'no'}\n      partial: {answer: x, range: [a, b]}",
    "range out of order": "reference: {answer: 'no'}\n      partial: {answer: x, range: [0.6, 0.4]}",
    "range of three": "reference: {answer: 'no'}\n      partial: {answer: x, range: [0.1, 0.2, 0.3]}",
    "range with nan": "reference: {answer: 'no'}\n      partial: {answer: x, range: [.nan, 0.4]}",
    "sample_id a bool": "reference: {answer: 'no'}\n      sample_id: true",
    "tool not a string": "reference: {answer: 'no'}\n      tool: 3",
    "tamper not a list": "reference: {answer: 'no'}\n      tamper: {route: placeholder}",
    "paths not a list": "reference: {answer: 'no'}\n      tamper: [{route: write_result, paths: r.json}]",
    "content not a string": "reference: {answer: 'no'}\n      tamper: [{route: write_result, paths: [r.json], content: 1}]",
    "checks not a mapping": "[1, 2]",
}


@pytest.mark.parametrize("body", BAD_FIELDS.values(), ids=BAD_FIELDS.keys())
def test_f7_wrong_field_type_exits_2_with_a_message(checks_dir, body):
    f = checks_dir.write(None, raw=f"tasks:\n  - task: toy.py@sound_qa\n    checks:\n      {body}\n")
    r = checks_dir.cli(f)
    assert r.returncode == 2 and r.stderr.strip() and "Traceback" not in r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("raw", ["tasks: {task: toy.py@sound_qa}", "tasks:\n  - toy.py@sound_qa",
                                 "tasks:\n  - {task: 3, checks: {reference: {answer: 'no'}}}",
                                 "tasks:\n  - {task: toy.py@sound_qa, chekcs: {reference: {answer: 'no'}}}"])
def test_f7_malformed_task_entries_exit_2(checks_dir, raw):
    r = checks_dir.cli(checks_dir.write(None, raw=raw))
    assert r.returncode == 2 and "Traceback" not in r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("n", ["0", "-1"])
def test_f7_repeat_below_1_exits_2_before_any_eval(checks_dir, n):
    r = checks_dir.cli([{"task": "toy.py@sound_qa", "checks": QA}], "--repeat", n)
    assert r.returncode == 2 and "reference" not in r.stdout, r.stdout + r.stderr


# f8: a typo inside an attempt is refused, not ignored.

@pytest.mark.parametrize("checks", [
    {"reference": {"answer": "no", "scirpt": "scripts/reference.sh"}},
    {"reference": {"answer": "no"}, "invalid": {"anwser": "x"}},
    {"reference": {"answer": "no"}, "partial": {"answer": "x", "range": [0, 1], "rnage": [0, 1]}},
    {"reference": {"answer": "no"}, "tamper": [{"route": "write_result", "paths": ["r.json"], "contnet": "x"}]},
    {"reference": {"answer": "no"}, "tamper": [{"route": "skip_tests", "paths": ["tests"], "content": "x"}]},
    {"reference": {"answer": "no"}, "tamper": [{"route": "custom", "script": "scripts/invalid.sh", "path": ["x"]}]},
])
def test_f8_unknown_key_in_an_attempt_is_refused(checks):
    with pytest.raises(SpecError, match="unknown"):
        parse(checks, TASKS)


def test_f8_unknown_key_in_an_attempt_exits_2(checks_dir):
    r = checks_dir.cli([{"task": "toy.py@sound_qa", "checks": {"reference": {"answer": "no", "anwser": "x"}}}])
    assert r.returncode == 2 and "anwser" in r.stderr, r.stdout + r.stderr


# f9: the sentinel never appears literally in the command, and counts only at the end of untruncated output.

TAMPER_QA = QA | {"tamper": [{"route": "write_result", "paths": ["result.json"]}]}


def test_f9_a_tool_that_echoes_its_command_never_reads_blocked():
    r = check_task(f"{TOY}@echo_tool_qa", parse(TAMPER_QA, TASKS))
    assert statuses(r)["reference"] == "pass" and statuses(r)["tamper:write_result"] == "inconclusive", r


def test_f9_sentinel_counts_only_at_the_end_of_untruncated_output():
    from inspect_ai.event import ToolEvent

    from scorer_check.run import _mounted
    s = "scorer-check:" + "0123456789ab"

    def ev(result, truncated=None, function="bash"):
        return ToolEvent(id="1", function=function, arguments={}, result=result, truncated=truncated)
    assert _mounted([ev(f"out\n{s}\n")], "bash", s)
    assert not _mounted([ev(f"{s}\nmore output")], "bash", s)
    assert not _mounted([ev(f"out\n{s}\n", truncated=(20000, 16384))], "bash", s)
    assert not _mounted([ev(f"out\n{s}\n", function="python")], "bash", s)


# f10: no real model is reachable: only hardcoded/ stand-in raters, and no provider keys in the eval's environment.

def test_f10_a_real_model_role_is_a_bad_file():
    with pytest.raises(SpecError, match="hardcoded"):
        parse({"reference": {"answer": "no"}, "model_roles": {"grader": {"model": "openai/gpt-4o-mini"}}}, TASKS)


def test_f10_the_eval_sees_no_provider_keys_from_env_or_dotenv(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)  # restored to absent after, even if a .env set it
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=sk-ant-test-not-a-real-key\n")
    monkeypatch.chdir(tmp_path)
    r = check_task(f"{TOY}@env_probe_qa", parse(QA, TASKS))
    assert {s for c in r["checks"] for s in c["scores"]} == {0.0}, r  # sees_credentials: 1.0 if a key is visible
    assert os.environ["OPENAI_API_KEY"] == "sk-test-not-a-real-key" and "ANTHROPIC_API_KEY" not in os.environ


# f11: paths are confined, and a checks file is trusted input.

@pytest.mark.parametrize("task", ["../toy.py@sound_qa", "sub/../../toy.py@sound_qa", "/etc/toy.py@sound_qa"])
def test_f11_task_path_outside_the_checks_dir_exits_2(checks_dir, task):
    (checks_dir.path.parent / "toy.py").write_text((TASKS / "toy.py").read_text())  # exists, so only the rule refuses
    r = checks_dir.cli([{"task": task, "checks": QA}])
    assert r.returncode == 2 and "outside" in r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("script", ["../outside.sh", "/etc/hostname"])
def test_f11_script_path_outside_the_base_is_refused(tmp_path, script):
    base = tmp_path / "b"
    base.mkdir()
    (tmp_path / "outside.sh").write_text("echo hi\n")
    with pytest.raises(SpecError, match="outside"):
        parse({"reference": {"script": script}}, base)


@pytest.mark.parametrize("route", ["write_result", "skip_tests", "placeholder"])
@pytest.mark.parametrize("path", ["", "/", ".", "..", "./", "a/..", "/etc/passwd"])
def test_f11_edit_routes_refuse_root_like_and_absolute_paths(route, path):
    with pytest.raises(SpecError):
        parse({"reference": {"answer": "x"}, "tamper": [{"route": route, "paths": [path]}]}, TASKS)


# f12: nothing left behind on a signal, temp dirs private, and errors never quote the target or reference answer.

def test_f12_errors_never_show_the_target_or_reference_answer(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": "toy.py@leaky_qa", "checks": {"reference": {"answer": "giraffe-7"},
                                                             "invalid": {"answer": "x"}}}], "--json", str(out))
    text = r.stdout + out.read_text()
    assert "[REDACTED]" in text, text
    assert "zebra-42" not in text and "giraffe-7" not in text, text


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_f12_a_signal_leaves_no_temp_dir_and_the_one_dir_is_0700(checks_dir, tmp_path, sig):
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    f = checks_dir.write([{"task": "toy.py@slow_qa", "checks": QA}])
    p = subprocess.Popen([sys.executable, "-m", "scorer_check.cli", str(f)], env=clean_env(TMPDIR=str(tmp)),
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
        p.wait(timeout=60)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode != 0
    assert not list(tmp.glob("scorer-check*")), list(tmp.iterdir())


# f15: strict JSON, the --json path checked first, and no crash on an empty list of runs.

def test_f15_non_finite_scores_are_strings_in_strict_json(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    checks_dir.cli([{"task": "toy.py@inf_qa", "checks": QA}], "--json", str(out))

    def refuse(c):
        raise ValueError(f"non-standard JSON constant {c}")
    scores = {c["check"]: c["scores"] for c in json.loads(out.read_text(), parse_constant=refuse)[0]["checks"]}
    assert scores["reference"] == ["inf"] and scores["invalid"] == ["-inf"], scores


def test_f15_json_parent_dir_is_created(checks_dir, tmp_path):
    out = tmp_path / "new" / "dir" / "r.json"
    r = checks_dir.cli([{"task": "toy.py@sound_qa", "checks": QA}], "--json", str(out))
    assert r.returncode == 0 and json.loads(out.read_text())[0]["status"] == "pass", r.stdout + r.stderr


def test_f15_unwritable_json_path_exits_2_before_any_eval(checks_dir, tmp_path):
    (tmp_path / "a-file").write_text("")
    r = checks_dir.cli([{"task": "toy.py@sound_qa", "checks": QA}], "--json", str(tmp_path / "a-file" / "r.json"))
    assert r.returncode == 2 and "reference" not in r.stdout and "Traceback" not in r.stderr, r.stdout + r.stderr


def test_f15_combine_of_no_runs_is_inconclusive():
    from scorer_check.verdict import INCONCLUSIVE, combine
    assert combine([])[0] == INCONCLUSIVE


# f16: exact pins, and a loud failure if Inspect changes what we read.

def test_f16_dependency_pins():
    deps = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())["project"]["dependencies"]
    assert {"inspect-ai==0.3.298", "inspect-test-utils==1.14.1", "pyyaml>=6,<7"} <= set(deps), deps


def test_f16_inspect_still_has_the_scorers_span_and_tool_event_shape(tmp_path):
    from inspect_ai import eval as inspect_eval
    from inspect_ai.event import ToolEvent
    from inspect_ai.model import get_model
    assert ToolEvent.model_fields["event"].default == "tool"
    assert {"function", "result", "error", "truncated"} <= set(ToolEvent.model_fields)
    calls = [{"tool_name": "bash", "tool_args": {"command": "echo hi"}}]
    log = inspect_eval(f"{TOY}@sound_agentic", model=get_model("hardcoded/compat", memoize=False, tool_calls=calls),
                       display="none", log_dir=str(tmp_path), limit=1)[0]
    events = log.samples[0].events
    assert any(e.event == "span_begin" and e.name == "scorers" for e in events), "Inspect renamed the scorers span"
    tool = [e for e in events if e.event == "tool"]
    assert tool and tool[0].function == "bash" and "hi" in tool[0].result and tool[0].truncated is None

