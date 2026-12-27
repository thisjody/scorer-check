"""scorer-check CHECKS.yaml [--task NAME] [--sample ID] [--json PATH] [--repeat N]

CHECKS.yaml:
    tasks:
      - task: path/to/task.py@task_name     # relative to this file
        checks: {reference: {script: ..., answer: ...}, invalid: {...}, ...}

Prints a table. Exit codes: 0 every task's reference passed and no check failed; 1 a check failed; 2 a bad
checks file; 3 no check failed but the evidence is short (a task was skipped, or its reference did not pass).
"""
import argparse
import json
import math
import os
import signal
import sys
from pathlib import Path

import yaml


def _quiet_trace() -> None:
    """Inspect's trace file can hold tool commands (the reference script). Keep it in our private temporary
    directory, which is deleted at exit (atexit, and the per-attempt directories in finally blocks). Must run
    before the first eval (Inspect reads the variable when it sets up its logger, not on import); the directory's
    atexit removal was registered before any eval, so it runs after Inspect's own close-and-compress.

    SIGINT stays Inspect's: it cancels the running sample, cleans up its sandbox and returns no log, and run.py then
    raises KeyboardInterrupt. SIGTERM is turned into the same interrupt (outside an eval, a plain KeyboardInterrupt),
    so a terminated run cleans up the same way instead of dying mid-eval."""
    from .run import workdir

    os.environ["INSPECT_TRACE_FILE"] = str(workdir() / "trace.log")

    def on_sigterm(signum, frame):
        handler = signal.getsignal(signal.SIGINT)  # whatever handles SIGINT now (in an eval, the event loop's)
        if callable(handler) and handler is not on_sigterm:
            handler(signal.SIGINT, frame)
        else:
            raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, on_sigterm)


def _repeat(v: str) -> int:
    try:
        n = int(v)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be a whole number >= 1, got {v!r}")
    return n


def load(checks: Path, only: str | None = None) -> list[tuple[str, str, "object"]]:
    """The checks file's entries as (label, task string, Spec). Raises SpecError on anything malformed."""
    from .spec import SpecError, inside, parse

    data = yaml.safe_load(checks.read_text())
    data = {} if data is None else data
    if not isinstance(data, dict) or set(data) - {"tasks"}:
        raise SpecError("the file must be a mapping with one key, tasks")
    entries = data.get("tasks") or []
    if not isinstance(entries, list):
        raise SpecError(f"tasks must be a list, got {type(entries).__name__}")
    base = checks.resolve().parent
    jobs = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or set(e) - {"task", "checks"} or not isinstance(e.get("task"), str):
            raise SpecError(f"tasks[{i}] must be a mapping with task (a string) and checks, and nothing else")
        label = e["task"]
        if only and only not in (label, label.rpartition("@")[2]):
            continue
        path, _, fn = label.partition("@")
        try:
            task = str(inside(base, path, "task")) + (f"@{fn}" if fn else "")
            spec = parse(e.get("checks") or {}, base)
        except SpecError as ex:
            raise SpecError(f"{label}: {ex}") from None
        jobs.append((label, task, spec))
    return jobs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="scorer-check", description="Check that a task's scores are right.")
    p.add_argument("checks", type=Path)
    p.add_argument("--task", help="only the entry whose task string, or name after @, matches")
    p.add_argument("--json", type=Path, help="write the results here")
    p.add_argument("--sample", help="probe this sample id in every selected task (overrides sample_id)")
    p.add_argument("--keep-hf-token", action="store_true",
                   help="leave HF_TOKEN set during evals (gated datasets); this also enables the "
                        "hf-inference-providers model provider")
    p.add_argument("--repeat", type=_repeat, default=1, help="run each attempt N times (N >= 1); a check passes only if all do")
    args = p.parse_args(argv)
    from .spec import SpecError

    try:
        jobs = load(args.checks, args.task)
    except (OSError, UnicodeDecodeError, yaml.YAMLError, SpecError) as ex:
        print(f"scorer-check: {args.checks}: {ex}", file=sys.stderr)
        return 2
    if not jobs:
        print("scorer-check: no tasks matched", file=sys.stderr)
        return 2
    for _, _, spec in jobs:
        spec.sample = args.sample if args.sample is not None else spec.sample
    if args.json:  # before any eval: a run should not end in a write that cannot happen
        try:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.touch()
        except OSError as ex:
            print(f"scorer-check: --json {args.json}: {ex}", file=sys.stderr)
            return 2
    _quiet_trace()
    from . import run
    from .run import check_task, prepare, table

    run.KEEP_HF_TOKEN = args.keep_hf_token

    probes = []  # every task loaded once before any eval: a checks entry the task contradicts exits 2 first
    for label, task, spec in jobs:
        try:
            probes.append(None if spec.model_scored and not spec.model_roles else prepare(task, spec))
        except SpecError as ex:
            print(f"scorer-check: {args.checks}: {label}: {ex}", file=sys.stderr)
            return 2
        except Exception:  # noqa: BLE001  a task that will not load is reported in its row, not here
            probes.append(None)
    try:
        results = [check_task(task, spec, args.repeat, name=label, probe=probe)
                   for (label, task, spec), probe in zip(jobs, probes)]
    except KeyboardInterrupt:  # SIGINT or SIGTERM: Inspect has cleaned up; atexit removes our temp directory
        print("scorer-check: interrupted", file=sys.stderr)
        return 130
    print(table(results))
    if args.json:
        args.json.write_text(json.dumps(_finite(results), indent=2, allow_nan=False) + "\n")
    return exit_code(results)


def _finite(v):
    """Strict JSON has no inf or nan: such a score is written as the string "inf", "-inf" or "nan"."""
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    if isinstance(v, dict):
        return {k: _finite(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [_finite(x) for x in v]
    return v


def exit_code(results: list[dict]) -> int:
    """1: a check failed. 3: none failed, but the evidence is short: some task's reference did not pass
    (inconclusive, or the task was skipped), or an attempt hit an environment error (task load, sandbox setup).
    0: every task's reference passed, no check failed and nothing hit an environment error."""
    if any(r["status"] == "fail" for r in results):
        return 1
    if any(c.get("environment_error") for r in results for c in r["checks"]):  # the task never got to be scored
        return 3
    if not all(any(c["kind"] == "reference" and c["status"] == "pass" for c in r["checks"]) for r in results):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
