"""Score checks for Inspect tasks: a good attempt scores high; empty, wrong and tampering attempts score low."""
from .run import check_task, table
from .spec import Spec, SpecError, parse
from .verdict import FAIL, INCONCLUSIVE, PASS, Outcome, evaluate

__all__ = ["check_task", "table", "parse", "Spec", "SpecError", "evaluate", "Outcome", "PASS", "FAIL", "INCONCLUSIVE"]
