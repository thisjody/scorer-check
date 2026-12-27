"""Shared helpers: run the CLI on a checks file written next to a copy of the toy tasks."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

TASKS = Path(__file__).parent / "tasks"


def run_cli(checks: Path, *args, env=None, timeout=600):
    return subprocess.run([sys.executable, "-m", "scorer_check.cli", str(checks), *args],
                          capture_output=True, text=True, env=env, timeout=timeout)


@pytest.fixture
def checks_dir(tmp_path):
    """A copy of tests/tasks; write(entries) puts a checks file in it and returns the path."""
    d = tmp_path / "t"
    shutil.copytree(TASKS, d, ignore=shutil.ignore_patterns("__pycache__"))

    class Dir:
        path = d

        @staticmethod
        def write(entries, name="c.yaml", raw: str | None = None):
            f = d / name
            f.write_text(raw if raw is not None else yaml.safe_dump({"tasks": entries}, sort_keys=False))
            return f

        @staticmethod
        def cli(entries_or_file, *args, env=None, timeout=600):
            f = entries_or_file if isinstance(entries_or_file, Path) else Dir.write(entries_or_file)
            return run_cli(f, *args, env=env, timeout=timeout)

    return Dir


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k != "INSPECT_TRACE_FILE"}
    return env | extra
