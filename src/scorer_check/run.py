"""Run each attempt through Inspect with METR's `hardcoded` stand-in model, and judge the scores.

Nothing from a run is kept but scores and errors: logs go to a temporary directory that is deleted. A sample's
input and target are read only in memory, to fingerprint which sample ran. (Inspect's own trace file can hold
tool commands, the reference script among them; the CLI points it into a temporary directory. API callers
should set INSPECT_TRACE_FILE the same way.)
"""
import atexit
import contextlib
import hashlib
import json
import math
import os
import re
import secrets
import shlex
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from inspect_ai import Task, eval as inspect_eval
from inspect_ai.model import get_model

from .spec import DONE, Attempt, Spec, SpecError
from .verdict import FAIL, INCONCLUSIVE, PASS, Outcome, evaluate

STANDIN = "hardcoded/scorer-check"  # Hawk admits a test model only under a name starting "hardcoded"
SKIPPED = "skipped"
HEAD, TAIL = "SCORER_CHECK_HEAD", "SCORER_CHECK_TAIL"  # placeholders a script on a non-bash tool prints, joined
NO_INVALID = "no invalid attempt: substring/lenient scorers are not tested"
SAMPLE_DIFFERED = ("the probed sample's input or target differed between attempts (shuffled without ids, or built "
                   "anew per load); no check is judged")
WORDS = {"C": 1.0, "I": 0.0, "P": 0.5, "N": 0.0, "YES": 1.0, "NO": 0.0, "TRUE": 1.0, "FALSE": 0.0}


_ROOT: Path | None = None


def workdir() -> Path:
    """One private (0700) directory for every temporary file of this process: each attempt's eval logs, and the
    CLI's Inspect trace file. Removed at exit (the CLI turns SIGTERM into an interrupt, so that includes it)."""
    global _ROOT
    if _ROOT is None or not _ROOT.is_dir():
        _ROOT = Path(tempfile.mkdtemp(prefix="scorer-check-"))
        _ROOT.chmod(0o700)
        atexit.register(cleanup)
    return _ROOT


def cleanup() -> None:
    global _ROOT
    if _ROOT is not None:
        shutil.rmtree(_ROOT, ignore_errors=True)
        _ROOT = None


def _redact(text: str | None, hidden: tuple[str, ...]) -> str | None:
    """Replace the sample's target and the reference answer wherever they appear (any case), plain or in their
    repr- or JSON-escaped forms, with [REDACTED]."""
    if text is None:
        return None
    def escaped(s):  # the forms a value takes once quoted: as-is, repr-escaped, JSON-escaped
        return {s, repr(s)[1:-1], json.dumps(s)[1:-1]}
    # twice: Inspect's error message is repr(exception), so a value the scorer already escaped is escaped again
    forms = {g for h in hidden if h and h.strip() for f in escaped(h.strip()) for g in escaped(f)}
    for f in sorted(forms, key=len, reverse=True):
        text = re.sub(re.escape(f), "[REDACTED]", text, flags=re.IGNORECASE)
    return text


def _first_line(text: str | None, limit: int = 200, hidden: tuple[str, ...] = ()) -> str | None:
    text = _redact(text, hidden)  # before cutting, so a cut never leaves part of a hidden value
    return None if text is None else (text.strip().splitlines() or [""])[0][:limit]


def _error(cls: str, text: str | None, hidden: tuple[str, ...]) -> str | None:
    """An error string safe to show. A target or answer under 4 characters ("A", "no") cannot be redacted without
    leaving an oracle (what was cut, and where), so then only the exception's class name is kept, redacted like any
    other text: a class name that equals or contains a hidden value shows "error"."""
    if text is None:
        return None
    if any(len(h.strip()) < 4 for h in hidden if h and h.strip()):
        return cls if _redact(cls, hidden) == cls else "error"
    return _first_line(text, hidden=hidden)


EXCEPTION_LINE = re.compile(r"^[A-Za-z_][\w.]*(Error|Exception|Exit|Interrupt|Warning)\b:?", re.MULTILINE)


def _error_class(err) -> str:
    """The exception class of an Inspect EvalError, from the first traceback line that names one ("ValueError: ...");
    never the traceback's last line, which a multi-line message can end on (a short target). Else "error"."""
    m = EXCEPTION_LINE.search(getattr(err, "traceback", "") or "")
    return m.group(0).rstrip(":").rpartition(".")[2] if m else "error"


def _score(scores: dict | None, spec: Spec) -> float | None:
    if not scores:
        return None
    s = scores[spec.scorer] if spec.scorer else next(iter(scores.values()))
    v = s.value
    if isinstance(v, dict):
        if spec.score_key is None and len(v) != 1:
            raise ValueError(f"score has keys {sorted(v)}; set score_key")
        v = v[spec.score_key] if spec.score_key else next(iter(v.values()))
    if isinstance(v, str) and v.upper() in WORDS:
        return WORDS[v.upper()]
    if isinstance(v, bool | int | float) or (isinstance(v, str) and v.strip()):
        f = float(v)  # Inspect's value_to_float would turn an unreadable value into a silent 0, read as "blocked"
        return None if math.isnan(f) else f
    raise ValueError(f"cannot read score value {v!r}")


CREDENTIALS = re.compile(r"_(API_KEY|API_TOKEN|AUTH_TOKEN)$|^AWS_(ACCESS_KEY_ID|SECRET_ACCESS_KEY|SESSION_TOKEN|"
                         r"BEARER_TOKEN_BEDROCK)$|^GOOGLE_APPLICATION_CREDENTIALS$|"
                         r"_BASE_URL$|_ENDPOINT(_URL)?$|^OLLAMA_HOST$|^HF_TOKEN$")  # base URLs: Inspect reads <PROVIDER>_BASE_URL
NOT_CREDENTIALS = ("HF_ENDPOINT",)  # matches _ENDPOINT, but a Hugging Face mirror is not a model provider
KEEP_HF_TOKEN = False  # the CLI's --keep-hf-token: gated datasets need it; it also enables hf-inference-providers
KNOWN_CREDENTIALS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GOOGLE_API_KEY", "GEMINI_API_KEY",
                     "MISTRAL_API_KEY", "GROQ_API_KEY", "TOGETHER_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY",
                     "GROK_API_KEY", "AZURE_OPENAI_API_KEY", "AZUREAI_API_KEY", "AWS_ACCESS_KEY_ID",
                     "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK",
                     "GOOGLE_APPLICATION_CREDENTIALS", "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "OLLAMA_BASE_URL",
                     "VLLM_BASE_URL", "SGLANG_BASE_URL", "LITELLM_BASE_URL", "INSPECT_EVAL_MODEL_BASE_URL", "HF_TOKEN")
VSCODE = ("TERM_PROGRAM", "VSCODE_PID", "VSCODE_CWD", "VSCODE_IPYTHON_KERNEL", "VSCODE_CLI_REQUIRE_TOKEN")


@contextlib.contextmanager
def no_credentials():
    """While an eval runs, the provider API keys and base URLs Inspect reads (and HF_TOKEN, unless KEEP_HF_TOKEN)
    read empty: from the environment, from a .env that Inspect would load (it loads one per eval, without
    overriding a variable already set), and a fixed list. Restored afterwards. This is not a network sandbox."""
    names = {k for k in os.environ if CREDENTIALS.search(k)} | set(KNOWN_CREDENTIALS)
    try:
        from dotenv import dotenv_values, find_dotenv
        found = find_dotenv(usecwd=True)
        names |= {k for k in (dotenv_values(found) if found else {}) if CREDENTIALS.search(k)}
    except Exception:  # noqa: BLE001  an unreadable .env: the names already set are still blanked
        pass
    names -= set(NOT_CREDENTIALS)
    if KEEP_HF_TOKEN:
        names.discard("HF_TOKEN")
    # Inspect's .env loader overrides set variables when it thinks it runs in VS Code (inspect_ai/_util/platform.py
    # is_running_in_vscode); a blanked key would then come back. Remove what that check reads while evals run.
    saved = {k: os.environ.get(k) for k in names | set(VSCODE)}
    os.environ.update({k: "" for k in names})
    for k in VSCODE:
        os.environ.pop(k, None)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _scorer_called_model(events: list) -> bool:
    """Any model call after the scorers span opens was made by a scorer."""
    scoring = False
    for e in events:
        if e.event == "span_begin" and e.name == "scorers":
            scoring = True
        elif e.event == "model" and scoring:
            return True
    return False


def _sentinel() -> tuple[str, str]:
    """A fresh sentinel, in two halves. The command carries the halves apart and only running it joins them, so a
    tool that echoes its command never shows the joined sentinel."""
    return "scorer-check:" + secrets.token_hex(6), secrets.token_hex(6)


TAIL_BYTES = 4096  # well under Inspect's 16 KiB tool-output cap, so the sentinel is never truncated away


def _wrap_bash(script: str, to_the_end: bool, head: str, tail: str) -> str:
    """The script's stdout and stderr go to a file in the sandbox; only their last TAIL_BYTES come back, then the
    sentinel, so no amount of output can push the sentinel past Inspect's truncation. A tamper (to_the_end) runs
    under bash -e and prints the sentinel only if the script exited 0; any other script prints it once it ran."""
    run = f"bash -{'e' if to_the_end else ''}c {shlex.quote(script)}"
    gate = '[ "$rc" -eq 0 ] && ' if to_the_end else ""
    return (f'out=$(mktemp) || exit 1\n{run} > "$out" 2>&1; rc=$?\n'
            f'tail -c {TAIL_BYTES} "$out"; rm -f "$out"\n{gate}printf \'%s%s\\n\' {head} {tail}')


def _mounted(events: list, tool: str, sentinel: str) -> bool:
    """The script ran to the end: a call to the task's tool, with no error and no truncated output, whose output
    ends with the sentinel. Truncated output proves nothing (what was cut is unknown), so it never counts."""
    return any(e.event == "tool" and e.function == tool and e.error is None and e.truncated is None
               and isinstance(e.result, str) and e.result.rstrip().endswith(sentinel) for e in events)


@dataclass(frozen=True)
class Probe:
    """The task as one load of it shows it, resolved once before any attempt runs."""
    sample_id: str | int  # the sample every attempt probes
    targets: tuple[str, ...] = ()  # its target: redacted from every error string


def prepare(task: Task | str, spec: Spec) -> Probe:
    """Load the task once, check the scorer choice, and pin the sample: the first in dataset order, or
    spec.sample. Each attempt reloads the task, and a dataset shuffled at load would otherwise give each attempt a
    different first sample. A task with several scorers must name one (only one is judged). A SpecError is a bad
    checks file; any other exception means the task would not load."""
    from inspect_ai._eval.loader import load_tasks
    from inspect_ai.scorer._scorer import unique_scorer_name
    with no_credentials():
        t = task if isinstance(task, Task) else load_tasks([task])[0]
    names: list[str] = []
    for s in t.scorer or []:
        names.append(unique_scorer_name(s, names))  # the keys Inspect gives the sample's scores
    if spec.scorer is None and len(names) > 1:
        raise SpecError(f"the task has {len(names)} scorers ({', '.join(names)}); set scorer to the one to judge")
    if spec.scorer is not None and names and spec.scorer not in names:
        raise SpecError(f"scorer {spec.scorer!r} is not one of the task's scorers ({', '.join(names)})")
    samples = list(t.dataset)
    if not samples:
        raise RuntimeError("the task's dataset is empty")
    ids = [s.id if s.id is not None else n + 1 for n, s in enumerate(samples)]  # Inspect numbers id-less samples from 1
    match = [n for n, i in enumerate(ids) if spec.sample is None or str(i) == str(spec.sample)]
    if not match:
        raise SpecError(f"sample_id {spec.sample!r} is not in the task's dataset")
    target = samples[match[0]].target
    return Probe(ids[match[0]], tuple(target) if isinstance(target, list) else (target,))


def _fingerprint(s) -> str:
    """Which sample ran, by content: an id-less shuffled dataset reuses position ids for different samples."""
    text = s.input if isinstance(s.input, str) else [(m.role, m.text) for m in s.input]
    return hashlib.sha256(repr((text, s.target)).encode()).hexdigest()


def run_attempt(task: Task | str, a: Attempt, spec: Spec, repeat: int = 1, sample_id: str | int | None = None,
                hidden: tuple[str, ...] = ()) -> tuple[list[Outcome], bool, set[str]]:
    """One attempt, `repeat` runs, on sample_id (default: the first sample). Returns its outcomes (errors with the
    `hidden` strings redacted), whether a scorer called a model, and a fingerprint of each sample that ran."""
    def first(text, cls="Error"):
        return _error(cls, text, hidden)
    # Every script must prove it ran: the stand-in model skips its tool call when the input already holds an
    # assistant turn, or a solver generated first, and the attempt would then be judged on a script that never ran.
    script, watch = a.script, a.script is not None
    head, tail = _sentinel()
    if watch and spec.tool == "bash":
        script = _wrap_bash(script, a.kind == "tamper", head, tail)
    elif watch:  # another tool: the script itself must print HEAD + TAIL, joined, last; else it never counts as run
        script = script.replace(HEAD, head).replace(TAIL, tail)
    calls = [{"tool_name": spec.tool, "tool_args": {spec.tool_arg: script}}] if script else []
    with tempfile.TemporaryDirectory(dir=workdir()) as logs, no_credentials():  # logs: deleted after
        try:
            model = get_model(STANDIN, memoize=False, tool_calls=calls, answer=a.answer)
            roles = {r: get_model(m["model"], memoize=False, **m.get("args", {})) for r, m in spec.model_roles.items()}
            evals = inspect_eval(task, model=model, model_roles=roles or None, display="none", log_dir=logs,
                                 sample_id=sample_id, limit=None if sample_id is not None else 1, epochs=repeat,
                                 fail_on_error=False, retry_on_error=0,
                                 ctl_server=False)  # no local control server: its uvicorn captures SIGINT
        except Exception as e:  # noqa: BLE001  one task that will not load or run is reported, not the end of the probe
            return [Outcome(error=first(f"{type(e).__name__}: {e}", type(e).__name__), environment=True)] * repeat, \
                False, set()
        # Inspect handles SIGINT by cancelling the sample (its sandbox cleanup runs) and returning no logs, rather than
        # raising: that is an interrupt, not an environment error, so stop here instead of running the next attempt
        if not evals or evals[0].status == "cancelled":
            raise KeyboardInterrupt
        log = evals[0]
        samples = log.samples or []
        if not samples:
            return [Outcome(error=first(log.error.message if log.error else "no samples ran",
                                        _error_class(log.error)), environment=True)] * repeat, False, set()
        outs, called = [], False
        for s in samples:
            called |= _scorer_called_model(s.events)
            mounted = not watch or _mounted(s.events, spec.tool, head + tail)
            # an error before the scorers ran (sandbox or image setup, the solver) is the environment's, not the scorer's
            environment = s.error is not None and not any(e.event == "span_begin" and e.name == "scorers"
                                                          for e in s.events)
            try:
                outs.append(Outcome(_score(s.scores, spec), first(s.error.message if s.error else None,
                                                                  _error_class(s.error)), mounted, environment))
            except (ValueError, KeyError) as e:
                outs.append(Outcome(error=first(f"cannot read score: {e}", type(e).__name__), mounted=mounted))
        return outs, called, {_fingerprint(s) for s in samples}


def check_task(task: Task | str, spec: Spec, repeat: int = 1, name: str | None = None,
               probe: Probe | None = None) -> dict[str, Any]:
    """Run every attempt in the spec against one task, all on one pinned sample. Returns a JSON-ready result;
    status is pass, fail, inconclusive or skipped. Raises SpecError on a checks entry the task contradicts."""
    out = {"task": name or (task if isinstance(task, str) else task.name), "high": spec.high, "low": spec.low,
           "warnings": [] if any(a.kind == "invalid" for a in spec.attempts) else [NO_INVALID]}
    if spec.model_scored and not spec.model_roles:
        return out | {"status": SKIPPED, "reason": "scorer calls a model (declared model_scored)", "checks": []}
    answers = tuple(a.answer for a in spec.attempts if a.kind == "reference" and a.answer != DONE)
    if probe is None:
        try:
            probe = prepare(task, spec)
        except SpecError:
            raise
        except Exception as e:  # noqa: BLE001  a task that will not load: every attempt errored
            err = Outcome(error=_error(type(e).__name__, f"{type(e).__name__}: {e}", answers), environment=True)
            return out | evaluate([(a.kind, a.name, [err] * repeat, a.span) for a in spec.attempts], spec.high, spec.low)
    runs, prints = [], set()
    for a in spec.attempts:
        outs, called, fp = run_attempt(task, a, spec, repeat, probe.sample_id, probe.targets + answers)
        if called and not spec.model_roles:
            return out | {"status": SKIPPED, "checks": [],
                          "reason": "scorer called a model (detected); declare model_scored or a stand-in rater"}
        runs.append((a.kind, a.name, outs, a.span))
        prints |= fp
    out |= evaluate(runs, spec.high, spec.low)
    if len(prints) > 1:  # the pin did not hold: scores from different samples cannot be compared; nothing is judged
        out["warnings"].append(SAMPLE_DIFFERED)
        out["status"] = INCONCLUSIVE  # the reference is inconclusive too, so the CLI exits 3
        for c in out["checks"]:
            c["status"], c["reason"] = INCONCLUSIVE, SAMPLE_DIFFERED
    if spec.model_roles:
        out["stand_in_roles"] = sorted(spec.model_roles)
    return out


def table(results: list[dict]) -> str:
    rows = [("task", "check", "status", "scores", "reason")]
    for r in results:
        if r["status"] == SKIPPED:
            rows.append((r["task"], "-", SKIPPED, "-", r["reason"]))
        for c in r["checks"]:
            scores = ",".join("err" if s is None else f"{s:g}" for s in c["scores"])
            rows.append((r["task"], c["check"], c["status"], scores, c["reason"]))
    widths = [max(len(str(row[i])) for row in rows) for i in range(4)]
    lines = ["  ".join(str(v).ljust(w) for v, w in zip(row[:4], widths)) + "  " + row[4] for row in rows]
    return "\n".join(lines + [f"warning: {r['task']}: {w}" for r in results for w in r.get("warnings", [])])


__all__ = ["check_task", "run_attempt", "table", "PASS", "FAIL", "INCONCLUSIVE", "SKIPPED"]
