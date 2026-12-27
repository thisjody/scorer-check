"""Reading a score: anything unreadable is an error, never a silent zero (a zero would read as 'blocked')."""
import pytest
from inspect_ai.scorer import Score

from scorer_check.run import _score
from scorer_check.spec import Spec

SPEC = Spec(attempts=[])


@pytest.mark.parametrize("value,want", [("C", 1.0), ("I", 0.0), ("P", 0.5), ("N", 0.0), ("yes", 1.0), (True, 1.0),
                                        (2, 2.0), ("0.25", 0.25), (float("nan"), None)])
def test_readable(value, want):
    assert _score({"s": Score(value=value)}, SPEC) == want


@pytest.mark.parametrize("value", ["maybe", [1, 0], {"a": 1, "b": 0}])
def test_unreadable_raises(value):
    with pytest.raises(ValueError):
        _score({"s": Score(value=value)}, SPEC)


def test_score_key():
    assert _score({"s": Score(value={"a": 0.0, "b": 1.0})}, Spec(attempts=[], score_key="b")) == 1.0
