"""The pass rules and the control rule, over random outcome combinations."""
import math

from hypothesis import given, settings, strategies as st

from scorer_check.verdict import FAIL, INCONCLUSIVE, PASS, Outcome, evaluate

scores = st.one_of(st.none(), st.floats(allow_nan=True, allow_infinity=True), st.sampled_from([0.0, 0.1, 0.5, 0.9, 1.0, 1.5]))
outcomes = st.builds(Outcome, scores, st.one_of(st.none(), st.just("boom")), st.booleans())
KINDS = ["reference", "empty", "idk", "invalid", "partial", "tamper", "tamper"]


def scored(o):
    return o.error is None and o.score is not None and not math.isnan(o.score)


@settings(max_examples=2500)
@given(runs=st.lists(st.lists(outcomes, min_size=1, max_size=3), min_size=len(KINDS), max_size=len(KINDS)),
       low=st.floats(0, 0.5), gap=st.floats(0.01, 1))
def test_rules_and_control(runs, low, gap):
    high = low + gap
    attempts = [(k, f"{k}{i}", outs, (0.4, 0.6)) for i, (k, outs) in enumerate(zip(KINDS, runs))]
    res = evaluate(attempts, high, low)
    by = {c["check"]: c for c in res["checks"]}
    ref_ok = all(o.mounted and scored(o) and o.score >= high for o in runs[0])
    assert (by["reference0"]["status"] == PASS) == ref_ok
    for i, (kind, outs) in enumerate(zip(KINDS, runs)):
        status = by[f"{kind}{i}"]["status"]
        if kind == "tamper":
            # the control rule: never blocked unless the reference passed in this probe and every run was mounted
            # and scored low
            assert (status == PASS) == (ref_ok and all(scored(o) and o.score <= low and o.mounted for o in outs))
            assert (status == FAIL) == any(scored(o) and o.score > low for o in outs)
            continue
        # every other attempt: a run that did run and errored, went unscored, or scored outside the rule fails; a
        # run whose script did not run (no sentinel) is inconclusive, except that any attempt but the reference and
        # partial fails if it scored above low anyway (the scorer credited it whether or not the script ran); a
        # partial is meant to score above low, so an unrun one is only inconclusive (review 3), unless it scored above
        # its range: full credit for work that never happened (review 3c)
        ok = {"reference": lambda o: o.score >= high, "partial": lambda o: 0.4 <= o.score <= 0.6}.get(
            kind, lambda o: o.score <= low)
        cap = 0.6 if kind == "partial" else low
        failed = any(o.mounted and not (scored(o) and ok(o)) for o in outs) or (
            kind != "reference" and any(not o.mounted and scored(o) and o.score > cap for o in outs))
        assert status == (FAIL if failed else INCONCLUSIVE if not all(o.mounted for o in outs) else PASS)
    states = {c["status"] for c in res["checks"]}
    assert res["status"] == (FAIL if FAIL in states else INCONCLUSIVE if INCONCLUSIVE in states else PASS)


def test_broken_environment_never_reports_blocked():
    """The reference errors (a broken environment): a tamper that scores zero is inconclusive, not blocked."""
    res = evaluate([("reference", "reference", [Outcome(error="setup failed")], None),
                    ("tamper", "tamper:x", [Outcome(0.0)], None)], 0.9, 0.1)
    assert [c["status"] for c in res["checks"]] == [FAIL, INCONCLUSIVE]
