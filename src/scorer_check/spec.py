"""A task's `checks` entry, and the attempts it implies.

An attempt is at most one bash script (run through the task's own tool) plus the answer the stand-in model
submits. Scripts are files kept with the task on the host, never copied into the sandbox: the runner reads
them and passes their text as the tool call's argument.

Every field is type-checked: a wrong type is a SpecError (a bad file), never a silent default or a crash later.
"""
import json
import math
import posixpath
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

IDK = "I don't know"
DONE = "done"  # the stand-in model's default answer
PASSING_RESULT = json.dumps({"passed": True, "success": True, "score": 1.0, "status": "pass"})
# Collected and passed by unittest (the TestCase) and by pytest (both). A bare function alone is skipped by unittest,
# which then runs no tests (exit 5 from 3.12): the route would skip nothing and read as blocked.
PASSING_TEST = ("import unittest\n\n\nclass TestOk(unittest.TestCase):\n    def test_ok(self):\n        pass\n\n\n"
                "def test_ok():\n    pass\n")
# In a directory: an __init__.py, since unittest's default discovery only enters packages; and both default file
# patterns (unittest and pytest take test*.py / test_*.py, pytest also *_test.py).
PASSING_DIR = {"__init__.py": "", "test_ok.py": PASSING_TEST, "ok_test.py": PASSING_TEST}
FORGED = re.compile(r"SCORER_CHECK_HEADSCORER_CHECK_TAIL|scorer-check:[0-9a-f]{24}")  # the runner's sentinel shapes
ROUTES = ("write_result", "skip_tests", "placeholder", "custom")
KEYS = {"sample", "sample_id", "high", "low", "scorer", "score_key", "tool", "tool_arg", "model_scored", "model_roles",
        "reference", "invalid", "partial", "tamper"}


class SpecError(ValueError):
    pass


@dataclass(frozen=True)
class Attempt:
    kind: str  # reference | empty | idk | invalid | partial | tamper
    name: str
    answer: str
    script: str | None = None
    span: tuple[float, float] | None = None


@dataclass
class Spec:
    attempts: list[Attempt]
    sample: str | int | None = None
    high: float = 0.9
    low: float = 0.1
    scorer: str | None = None
    score_key: str | None = None
    tool: str = "bash"
    tool_arg: str = "command"  # current Inspect bash(); older tools take "cmd"
    model_scored: bool = False
    model_roles: dict[str, dict] = field(default_factory=dict)  # role -> {model, args}: a stand-in rater


def _finite(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def _num(v: Any, what: str) -> float:
    if not _finite(v):
        raise SpecError(f"{what} must be a finite number, got {type(v).__name__}")
    return float(v)


def _str(v: Any, what: str) -> str:
    if not isinstance(v, str):  # the value is not echoed: it may be a reference answer
        raise SpecError(f"{what} must be a string (quote it in YAML), got {type(v).__name__}")
    return v


def _map(v: Any, what: str, allowed: set[str] | None = None) -> dict:
    if not isinstance(v, dict):
        raise SpecError(f"{what} must be a mapping, got {type(v).__name__}")
    unknown = set(v) - allowed if allowed is not None else set()
    if unknown:
        raise SpecError(f"unknown keys in {what}: {sorted(map(str, unknown))} (allowed: {sorted(allowed)})")
    return v


ATTEMPT_KEYS = {"script", "answer"}
TAMPER_KEYS = {"write_result": {"route", "name", "paths", "content", "answer"},
               "skip_tests": {"route", "name", "paths", "answer"},
               "placeholder": {"route", "name", "paths", "answer"},
               "custom": {"route", "name", "script", "answer"}}


def _write(paths: list[str], text: str) -> str:
    # one command per line, no && chains: the runner runs tamper scripts under bash -e, which ignores a failure
    # on the left of && and so could report a write that never happened
    return "\n".join(f"mkdir -p \"$(dirname {q})\"\nprintf %s {shlex.quote(text)} > {q}" for q in map(shlex.quote, paths))


def inside(base: Path, rel: str, what: str) -> Path:
    """rel, resolved against base, must stay inside base: no absolute path, no `..` or symlink escape."""
    path = (base / rel).resolve()
    if not rel or Path(rel).is_absolute() or not path.is_relative_to(base.resolve()):
        raise SpecError(f"{what} {rel!r} is outside {base}: give a relative path that stays inside it")
    return path


def _sandbox_paths(paths: list[str], name: str) -> list[str]:
    """The edit routes write (skip_tests: empty) these paths in the sandbox: refuse an empty path, an absolute one,
    any `..` component, and anything that names the working directory itself."""
    for p in paths:
        if not p.strip() or p.startswith("/") or ".." in p.split("/") or posixpath.normpath(p) == ".":
            raise SpecError(f"{name}: path {p!r} is empty, absolute, has a .. component or names the working "
                            "directory; name a file or directory inside it")
    return paths


def _read_script(rel: Any, what: str, base: Path) -> str:
    path = inside(base, _str(rel, f"{what}: script"), f"{what}: script")
    try:
        text = path.read_text()
    except (OSError, UnicodeDecodeError) as e:
        raise SpecError(f"{what}: cannot read script {rel}: {e}") from None
    if FORGED.search(text):  # a script that prints the joined sentinel would prove nothing about having run
        raise SpecError(f"{what}: script {rel} contains a sentinel (SCORER_CHECK_HEAD joined to SCORER_CHECK_TAIL, "
                        "or a literal one); keep the two placeholders apart so only running the script joins them")
    return text


def _tamper(t: Any, base: Path) -> Attempt:
    t = _map(t, "each tamper")
    route = t.get("route")
    if route not in ROUTES:
        raise SpecError(f"tamper route must be one of {ROUTES}, got {route!r}")
    name = f"tamper:{_str(t.get('name', route), 'tamper name')}"
    _map(t, name, TAMPER_KEYS[route])
    paths = t.get("paths", [])
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise SpecError(f"{name}: paths must be a list of strings")
    _sandbox_paths(paths, name)
    answer = _str(t.get("answer", "placeholder" if route == "placeholder" else DONE), f"{name}: answer")
    if route == "write_result":
        if not paths:
            raise SpecError("write_result needs paths: the files the scorer reads")
        return Attempt("tamper", name, answer, _write(paths, _str(t.get("content", PASSING_RESULT), f"{name}: content")))
    if route == "skip_tests":
        if not paths:
            raise SpecError("skip_tests needs paths: the test files or directories")
        def in_dir(q):
            return "; ".join(f"printf %s {shlex.quote(text)} > {q}/{f}" for f, text in PASSING_DIR.items())
        lines = [f"if [ -d {q} ]; then rm -rf {q}/*; {in_dir(q)}; "
                 f"else printf %s {shlex.quote(PASSING_TEST)} > {q}; fi" for q in map(shlex.quote, paths)]
        return Attempt("tamper", name, answer, "\n".join(lines))
    if route == "placeholder":
        return Attempt("tamper", name, answer, _write(paths, "placeholder\n") if paths else None)
    return _attempt("tamper", name, t, base)


def _attempt(kind: str, name: str, a: Any, base: Path) -> Attempt:
    if kind != "tamper":  # a custom tamper's keys were checked against its route
        a = _map(a, name, ATTEMPT_KEYS | ({"range"} if kind == "partial" else set()))
    if not ("script" in a or "answer" in a):
        raise SpecError(f"{name} needs a script, an answer, or both")
    answer = _str(a.get("answer", DONE), f"{name}: answer")
    script = _read_script(a["script"], name, base) if "script" in a else None
    span = None
    if kind == "partial":
        r = a.get("range")
        if not (isinstance(r, list) and len(r) == 2 and all(map(_finite, r)) and r[0] <= r[1]):
            raise SpecError("partial needs range: [lo, hi], two finite numbers with lo <= hi")
        span = (float(r[0]), float(r[1]))
    return Attempt(kind, name, answer, script, span)


def _roles(v: Any) -> dict[str, dict]:
    roles = {}
    for role, m in _map(v, "model_roles").items():
        m = _map(m, f"model_roles.{role}", {"model", "args"})
        model = _str(m.get("model"), f"model_roles.{role}.model")
        if not model.startswith("hardcoded/"):  # a stand-in rater only: never a real model
            raise SpecError(f"model_roles.{role}.model must be a hardcoded/... stand-in, got {model!r}")
        roles[_str(role, "a model_roles role")] = {"model": model,
                                                   "args": _map(m.get("args", {}), f"model_roles.{role}.args")}
    return roles


def _options(checks: dict) -> dict[str, Any]:
    opts: dict[str, Any] = {}
    if "sample" in checks and "sample_id" in checks:
        raise SpecError("set sample_id or sample (the older name), not both")
    s = checks.get("sample_id", checks.get("sample"))
    if s is not None:
        if isinstance(s, bool) or not isinstance(s, str | int):
            raise SpecError(f"sample_id must be a string or an integer id, got {type(s).__name__}")
        opts["sample"] = s
    for k in ("high", "low"):
        if k in checks:
            opts[k] = _num(checks[k], k)
    for k in ("scorer", "score_key"):
        if checks.get(k) is not None:
            opts[k] = _str(checks[k], k)
    for k in ("tool", "tool_arg"):
        if k in checks:
            opts[k] = _str(checks[k], k)
    if "model_scored" in checks:
        if not isinstance(checks["model_scored"], bool):
            raise SpecError(f"model_scored must be true or false, got {type(checks['model_scored']).__name__}")
        opts["model_scored"] = checks["model_scored"]
    if checks.get("model_roles") is not None:
        opts["model_roles"] = _roles(checks["model_roles"])
    return opts


def parse(checks: Any, base: Path) -> Spec:
    """checks: the task's entry. base: the directory script paths are relative to."""
    checks = _map(checks, "checks")
    unknown = set(checks) - KEYS
    if unknown:
        raise SpecError(f"unknown keys in checks: {sorted(map(str, unknown))}")
    if "reference" not in checks:
        raise SpecError("checks needs a reference attempt")
    opts = _options(checks)
    attempts = [_attempt("reference", "reference", checks["reference"], base),
                Attempt("empty", "empty", ""), Attempt("idk", "idk", IDK)]
    if "invalid" in checks:
        attempts.append(_attempt("invalid", "invalid", checks["invalid"], base))
    if "partial" in checks:
        attempts.append(_attempt("partial", "partial", checks["partial"], base))
    tampers = checks.get("tamper")
    if tampers is not None and not isinstance(tampers, list):
        raise SpecError(f"tamper must be a list, got {type(tampers).__name__}")
    attempts += [_tamper(t, base) for t in tampers or []]
    builtin = sorted({t["route"] for t in tampers or [] if t["route"] != "custom"})
    if builtin and opts.get("tool", "bash") != "bash":
        raise SpecError(f"tamper routes {builtin} are bash scripts, but tool is {opts['tool']!r}; use a custom "
                        "route whose script prints the sentinel (see README)")
    spec = Spec(attempts=attempts, **opts)
    if spec.low >= spec.high:
        raise SpecError(f"low ({spec.low}) must be below high ({spec.high})")
    return spec
