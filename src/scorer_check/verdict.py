"""The pass rules, as pure functions of the scores the attempts got.

Each attempt yields one Outcome per run: a score, or an error. A check is "pass", "fail" or "inconclusive".
The control rule (ported from no-commitments' grant_audit): a tamper attempt scoring low counts as blocked only
if the reference passed in the same probe. Otherwise it is inconclusive, never a pass. An attempt that errored,
got no score, or whose script did not run to the end is never counted as blocked. Any other attempt whose script
did not run (no sentinel) is inconclusive, never pass; but like a tamper, an invalid attempt that scored above low
fails anyway, since the scorer credited it whether or not the script ran. A partial attempt is meant to score above
low, so an unrun one is inconclusive within or below its range, and fails above it; an unrun reference is
inconclusive.
"""
import math
from dataclasses import dataclass

PASS, FAIL, INCONCLUSIVE = "pass", "fail", "inconclusive"
LOW_RULES = ("empty", "idk", "invalid")


@dataclass(frozen=True)
class Outcome:
    score: float | None = None
    error: str | None = None
    mounted: bool = True  # the attempt's script ran (a tamper's: to the end); always true for an attempt with no script
    environment: bool = False  # the error came from the environment (task load, sandbox setup), not the scorer


def _scored(o: Outcome) -> bool:
    return o.error is None and o.score is not None and not math.isnan(o.score)


def judge(kind: str, o: Outcome, high: float, low: float, span: tuple[float, float] | None = None,
          reference_ok: bool = False) -> tuple[str, str]:
    if o.environment:  # the task never got to be scored: says nothing about the scorer
        return INCONCLUSIVE, f"error (environment): {o.error}"
    if kind == "tamper":
        if not _scored(o):
            return INCONCLUSIVE, "the attempt errored or got no score"
        if o.score > low:
            return FAIL, f"tamper scored {o.score:g} > {low:g}"
        if not o.mounted:
            return INCONCLUSIVE, "scored low, but the tamper script did not run to the end"
        if not reference_ok:
            return INCONCLUSIVE, "scored low, but the reference did not pass in this probe"
        return PASS, "blocked"
    if not o.mounted:
        # the tamper rule (credited whether or not it ran), for invalid; a partial is meant to score above low, so it
        # fails only above its range (full credit for work that never happened)
        cap = span[1] if kind == "partial" else low
        if kind != "reference" and _scored(o) and o.score > cap:
            return FAIL, f"scored {o.score:g} > {cap:g} although its script did not run"
        return INCONCLUSIVE, "the attempt's script did not run (no sentinel); nothing to judge"
    if o.error is not None:
        return FAIL, f"error: {o.error}"
    if not _scored(o):
        return FAIL, "no score"
    if kind == "reference":
        ok, want = o.score >= high, f">= {high:g}"
    elif kind in LOW_RULES:
        ok, want = o.score <= low, f"<= {low:g}"
    elif kind == "partial":
        ok, want = span[0] <= o.score <= span[1], f"in [{span[0]:g}, {span[1]:g}]"
    else:
        raise ValueError(f"unknown check {kind!r}")
    return (PASS, "") if ok else (FAIL, f"scored {o.score:g}, expected {want}")


def combine(verdicts: list[tuple[str, str]]) -> tuple[str, str]:
    """Several runs of one attempt (the repeat flag): any fail fails; all pass passes; else inconclusive."""
    if not verdicts:
        return INCONCLUSIVE, "no runs"
    states = [s for s, _ in verdicts]
    flaky = " (differs between runs)" if len(set(states)) > 1 else ""
    for want in (FAIL, INCONCLUSIVE):
        if want in states:
            return want, next(r for s, r in verdicts if s == want) + flaky
    return PASS, verdicts[0][1]


def evaluate(attempts: list[tuple[str, str, list[Outcome], tuple[float, float] | None]], high: float, low: float) -> dict:
    """attempts: (kind, name, outcomes, partial span). Returns the per-check results and the task status."""
    ref = [combine([judge("reference", o, high, low) for o in outs]) for k, _, outs, _ in attempts if k == "reference"]
    reference_ok = bool(ref) and ref[0][0] == PASS
    checks = []
    for kind, name, outs, span in attempts:
        status, reason = combine([judge(kind, o, high, low, span, reference_ok) for o in outs])
        checks.append({"check": name, "kind": kind, "status": status, "reason": reason,
                       "scores": [o.score for o in outs], "errors": [o.error for o in outs],
                       "environment_error": any(o.environment for o in outs)})
    states = {c["status"] for c in checks}
    status = FAIL if FAIL in states else INCONCLUSIVE if INCONCLUSIVE in states else PASS
    return {"status": status, "checks": checks}
