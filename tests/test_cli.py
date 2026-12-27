"""The CLI's exit codes and JSON, the spec's refusals, and where the reference script does and does not end up."""
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scorer_check import SpecError, parse

TASKS = Path(__file__).parent / "tasks"
MARK = "{s += $1} END"  # part of the reference script


def cli(*args, env=None):
    return subprocess.run([sys.executable, "-m", "scorer_check.cli", str(TASKS / "checks.yaml"), *args],
                          capture_output=True, text=True, env=env)


def test_exit_codes_and_json(tmp_path):
    ok = cli("--task", "sound_qa", "--json", str(tmp_path / "r.json"))
    assert ok.returncode == 0, ok.stderr
    assert json.loads((tmp_path / "r.json").read_text())[0]["status"] == "pass"
    bad = cli("--task", "substring_qa")
    assert bad.returncode == 1 and "fail" in bad.stdout
    assert cli("--task", "no_such_task").returncode == 2


def test_bad_checks_file_exits_2(tmp_path):
    f = tmp_path / "c.yaml"
    f.write_text("tasks:\n  - task: toy.py@sound_qa\n    checks: {refrence: {answer: x}}\n")
    r = subprocess.run([sys.executable, "-m", "scorer_check.cli", str(f)], capture_output=True, text=True)
    assert r.returncode == 2 and "unknown keys" in r.stderr


@pytest.mark.parametrize("checks", [{}, {"reference": {}}, {"reference": {"answer": "x"}, "partial": {"answer": "y"}},
                                    {"reference": {"answer": "x"}, "tamper": [{"route": "nope"}]},
                                    {"reference": {"answer": "x"}, "tamper": [{"route": "write_result"}]},
                                    {"reference": {"answer": "x"}, "low": 0.9, "high": 0.9}])
def test_spec_refusals(checks):
    with pytest.raises(SpecError):
        parse(checks, TASKS)


def _files_with_mark(root: Path):  # Inspect gzips its trace file at exit
    read = lambda p: gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()  # noqa: E731
    return [p for p in root.rglob("*") if p.is_file() and MARK.encode() in read(p)]


def test_reference_script_stays_out_of_inspect_traces(tmp_path):
    """Shown red first: a bare run leaves the reference script in Inspect's trace file; the CLI's leaves none."""
    bare, ours = tmp_path / "bare", tmp_path / "ours"
    probe = ("from scorer_check import check_task, parse; from pathlib import Path; import yaml; "
             f"t = Path({str(TASKS)!r}); c = yaml.safe_load((t / 'checks.yaml').read_text())['tasks'][2]['checks']; "
             "check_task(str(t / 'toy.py') + '@sound_agentic', parse(c, t))")
    env = os.environ | {"XDG_DATA_HOME": str(bare)}
    env.pop("INSPECT_TRACE_FILE", None)
    subprocess.run([sys.executable, "-c", probe], check=True, env=env, capture_output=True)
    assert _files_with_mark(bare), "the negative control found no trace: this test would prove nothing"
    r = cli("--task", "sound_agentic", env=env | {"XDG_DATA_HOME": str(ours)})
    assert r.returncode == 0, r.stdout + r.stderr
    assert not _files_with_mark(ours)
