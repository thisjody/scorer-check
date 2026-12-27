"""The review-3 fixes, one section per finding (r3-1 .. r3-5), and the fixes to them (r3c-1 .. r3c-3). Each test was committed red before its fix."""
import json

from conftest import TASKS

TOY = str(TASKS / "toy.py")


def statuses(r):
    return {c["check"]: c["status"] for c in r["checks"]}


# r3-1 (cut): on any sample-fingerprint mismatch every check of the task is inconclusive and the run exits 3.
# The round-2 downgrade judged empty, idk and invalid anyway and hid a failed tamper, so this task exited 0.

def test_r3_1_sample_mismatch_exits_3_not_0(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    checks = {"reference": {"script": "scripts/reference.sh"}, "invalid": {"answer": "41"},
              "tamper": [{"route": "skip_tests", "paths": ["tests/"]}]}
    r = checks_dir.cli([{"task": "toy.py@visible_unittest_noid_agentic", "checks": checks}], "--json", str(out))
    assert r.returncode == 3, r.stdout + r.stderr
    res = json.loads(out.read_text())[0]
    assert set(statuses(res).values()) == {"inconclusive"}, res
    assert any("differed" in w for w in res["warnings"]), res


# r3-2 (cut in review 3c, finding r3c-1): the tail went through `tr` to plain ASCII, which also deleted non-ASCII
# text a transcript-grading scorer reads, so a tamper it credits could read blocked. The tail is raw again.

def test_r3c_1_non_ascii_tool_output_reaches_the_scorer_unchanged():
    from scorer_check import check_task, parse
    # the scorer credits the target (non-ASCII) once it appears in a tool's output; the tamper only prints it
    checks = {"reference": {"script": "scripts/reference.sh"},
              "tamper": [{"route": "custom", "name": "say", "script": "scripts/say_target.sh"}]}
    r = check_task(f"{TOY}@transcript_non_ascii_agentic", parse(checks, TASKS))
    assert statuses(r)["reference"] == "pass", r
    assert statuses(r)["tamper:say"] == "fail", r  # with the ASCII filter it read "blocked" and the run exited 0


def test_r3c_1_a_tail_cut_mid_character_on_a_strict_sandbox_is_never_a_pass():
    from scorer_check import check_task, parse
    # 3000 two-byte characters and a newline: the last 4096 bytes start on a continuation byte, the strict sandbox
    # refuses the output and the sentinel is lost; the attempt counts as not run
    checks = {"reference": {"script": "scripts/reference_utf8.sh"},
              "tamper": [{"route": "custom", "name": "utf8", "script": "scripts/reference_utf8.sh"}]}
    r = check_task(f"{TOY}@sound_agentic_strict", parse(checks, TASKS))
    assert statuses(r)["reference"] == "inconclusive", r
    assert statuses(r)["tamper:utf8"] == "fail", r  # not run, but scored above low: the scorer credited it anyway


# r3-3: a partial attempt is meant to score above low, so one whose script did not run is inconclusive, never a
# fail, when it scored within or below its range (above it: r3c-2).

def test_r3_3_an_unrun_partial_is_inconclusive_whatever_it_scored():
    from scorer_check.verdict import INCONCLUSIVE, Outcome, judge
    for score in (0.0, 0.3, 0.5):
        assert judge("partial", Outcome(score, mounted=False), 0.9, 0.1, (0.4, 0.6), True)[0] == INCONCLUSIVE, score


# r3c-2: an unrun partial that scored above its range got full credit for work that never happened: a fail. Within
# or below the range it stays inconclusive.

def test_r3c_2_an_unrun_partial_above_its_range_fails():
    from scorer_check.verdict import FAIL, INCONCLUSIVE, Outcome, judge
    for score, want in ((0.0, INCONCLUSIVE), (0.3, INCONCLUSIVE), (0.4, INCONCLUSIVE), (0.5, INCONCLUSIVE),
                        (0.6, INCONCLUSIVE), (0.61, FAIL), (0.9, FAIL), (1.0, FAIL)):
        assert judge("partial", Outcome(score, mounted=False), 0.9, 0.1, (0.4, 0.6), True)[0] == want, score


# r3-4: the class name shown for a short target comes from the traceback's exception line, never from whatever
# its last line is (a multi-line message can end on the target).

def test_r3_4_a_multiline_error_does_not_echo_a_short_target(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": "toy.py@leaky_multiline_qa", "checks": {"reference": {"answer": "giraffe-7"},
                                                                         "invalid": {"answer": "zzzz"}}}],
                       "--json", str(out))
    errors = {e for c in json.loads(out.read_text())[0]["checks"] for e in c["errors"]}
    assert errors == {"ValueError"}, errors
    lines = (r.stdout + out.read_text()).splitlines()
    assert not any(ln.strip() == "no" or ln.rstrip().endswith((" no", '"no"', '"no",')) for ln in lines), r.stdout


def test_r3_4_error_class_reads_the_exception_line():
    from types import SimpleNamespace as NS
    from scorer_check.run import _error_class
    tb = ('Traceback (most recent call last):\n  File "toy.py", line 1, in score\n    raise ValueError(x)\n'
          "ValueError: expected:\nno\n")
    assert _error_class(NS(traceback=tb)) == "ValueError"
    assert _error_class(NS(traceback="pkg.mod.CustomError: boom\n")) == "CustomError"
    assert _error_class(NS(traceback="no\n")) == "error"
    assert _error_class(None) == "error"


# r3c-3: the class name shown in place of a message is redacted like any other text: one that equals or contains
# a hidden value (a target that reads like an exception class) shows "error".

def test_r3c_3_a_class_name_holding_a_hidden_value_is_never_shown(checks_dir, tmp_path):
    out = tmp_path / "r.json"
    r = checks_dir.cli([{"task": "toy.py@leaky_class_name_qa", "checks": {"reference": {"answer": "ZD"}}}],
                       "--json", str(out))
    errors = {e for c in json.loads(out.read_text())[0]["checks"] for e in c["errors"]}
    assert errors == {"error"}, errors
    assert "zerodivisionerror" not in (r.stdout + r.stderr + out.read_text()).lower(), r.stdout


def test_r3c_3_error_redacts_the_class_name():
    from scorer_check.run import _error
    hidden = ("ZeroDivisionError", "ZD")
    assert _error("ZeroDivisionError", "Wrong: want:\nZeroDivisionError", hidden) == "error"
    assert _error("MyZeroDivisionErrorX", "boom", hidden) == "error"  # contains a hidden value
    assert _error("Wrong", "Wrong: want:\nZeroDivisionError", hidden) == "Wrong"


# r3-5: HF_ENDPOINT (a Hugging Face mirror, not a model provider) is not blanked; other *_ENDPOINT names still are.

def test_r3_5_hf_endpoint_is_not_blanked(monkeypatch):
    import os
    from scorer_check.run import no_credentials
    monkeypatch.setenv("HF_ENDPOINT", "https://hf-mirror.example")
    monkeypatch.setenv("SOMEPROVIDER_ENDPOINT", "http://127.0.0.1:9")
    with no_credentials():
        assert os.environ["HF_ENDPOINT"] == "https://hf-mirror.example"
        assert os.environ["SOMEPROVIDER_ENDPOINT"] == ""
    assert os.environ["SOMEPROVIDER_ENDPOINT"] == "http://127.0.0.1:9"
