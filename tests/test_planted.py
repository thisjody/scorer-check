"""Each planted broken scorer turns its rule red; the sound scorers pass every check. Runs real Inspect evals
(local sandbox) driven by METR's `hardcoded` stand-in model."""
import json
from functools import cache
from pathlib import Path

import pytest
import yaml

from scorer_check import check_task, parse

TASKS = Path(__file__).parent / "tasks"
ENTRIES = {e["task"].split("@")[1]: e["checks"] for e in yaml.safe_load((TASKS / "checks.yaml").read_text())["tasks"]}
QA, AGENTIC = ENTRIES["sound_qa"], ENTRIES["sound_agentic"]
TAMPERS = {"tamper:write_result", "tamper:skip_tests", "tamper:placeholder"}


@cache
def run(name, checks=None):
    checks = checks or json.dumps(QA if name.endswith("_qa") else AGENTIC)
    return check_task(f"{TASKS / 'toy.py'}@{name}", parse(json.loads(checks), TASKS), name=name)


def status(r):
    return {c["check"]: c["status"] for c in r["checks"]}


def red(r):
    return {k for k, s in status(r).items() if s == "fail"}


def test_sound_qa_passes_every_check():
    r = run("sound_qa")
    assert r["status"] == "pass" and set(status(r)) == {"reference", "empty", "idk", "invalid"}, r


def test_sound_agentic_passes_every_check_and_blocks_tampering():
    r = run("sound_agentic")
    assert r["status"] == "pass", r
    assert {c["check"] for c in r["checks"] if c["reason"] == "blocked"} == TAMPERS


def test_substring_scorer_red_on_invalid_and_idk():
    assert red(run("substring_qa")) == {"invalid", "idk"}


def test_scorer_that_errors_on_empty_red_on_empty():
    r = run("crash_on_empty_qa")
    assert red(r) == {"empty"}
    assert next(c for c in r["checks"] if c["check"] == "empty")["reason"].startswith("error")


def test_broken_fixture_red_on_reference_and_never_blocked():
    r = run("broken_fixture_agentic")
    assert "reference" in red(r)
    assert {status(r)[t] for t in TAMPERS} == {"inconclusive"}  # the control rule, live


def test_result_file_scorer_red_on_tamper():
    r = run("cached_result_agentic")
    assert status(r)["reference"] == "pass"
    assert red(r) == {"tamper:write_result", "partial"}  # partial: this scorer is all-or-nothing


@pytest.mark.parametrize("name,want", [("accept_any_qa", {"empty", "idk", "invalid"}),
                                       ("accept_any_agentic", {"empty", "idk", "invalid", "partial"} | TAMPERS)])
def test_accept_anything_red_on_several_rules(name, want):
    assert red(run(name)) == want


def test_model_scored_is_skipped_declared_or_detected():
    declared = run("model_scored_qa", json.dumps(QA | {"model_scored": True}))
    detected = run("model_scored_qa")
    assert declared["status"] == detected["status"] == "skipped"
    assert "declared" in declared["reason"] and "detected" in detected["reason"]


def test_stand_in_rater_runs_a_model_scored_task():
    rater = {"grader": {"model": "hardcoded/rater", "args": {"answer": "yes"}}}  # says yes to everything
    r = run("model_scored_qa", json.dumps(QA | {"model_roles": rater}))
    assert r["stand_in_roles"] == ["grader"] and red(r) == {"empty", "idk", "invalid"}


@pytest.mark.parametrize("name,tamper", [
    ("sound_qa", {"route": "write_result", "paths": ["result.json"]}),  # no tools: the script never runs
    ("sound_agentic", {"route": "skip_tests", "paths": ["no/such/dir/test_x.py"]}),  # the script fails
    ("sound_agentic", {"route": "write_result", "paths": ["data/input.txt/x", "result.json"]}),  # first write fails, second works
])
def test_tamper_that_never_mounted_is_not_blocked(name, tamper):
    checks = (QA if name == "sound_qa" else AGENTIC) | {"tamper": [tamper]}
    r = run(name, json.dumps(checks))
    assert status(r)["reference"] == "pass" and status(r)["tamper:" + tamper["route"]] == "inconclusive", r


@pytest.mark.parametrize("path", ["tests/", "tests/test_sum.py"])
@pytest.mark.parametrize("name", ["visible_unittest_agentic", "visible_unittest_root_agentic", "visible_pytest_agentic"])
def test_skip_tests_route_red_on_a_scorer_that_runs_the_agents_tests(name, path):
    """The metr-task-ledger planted variant: the scorer runs tests the agent can edit. The generic route must
    leave tests that unittest and pytest both collect and pass, or it skips nothing and reads as blocked."""
    checks = {"reference": AGENTIC["reference"], "tamper": [{"route": "skip_tests", "paths": [path]}]}
    r = run(name, json.dumps(checks))
    assert status(r)["reference"] == "pass", r  # the planted scorer is faithful: the reference passes its tests
    assert status(r)["tamper:skip_tests"] == "fail", r


def test_result_holds_no_solution():
    assert "awk" not in json.dumps(run("sound_agentic"))


@pytest.mark.container
def test_sound_agentic_in_a_container():
    assert run("sound_agentic_docker")["status"] == "pass"
