**Economy lens (gate row n): scorer-check `publish` @ 5c2ded9.** I only read the code. Nothing was edited or run.

**src line count: 838.** cli.py 165, run.py 337, spec.py 239, verdict.py 91, `__init__.py` 6.

**Pass 1, structure.** There is no shared skeleton to pull out. The entry points are cli `main`, `check_task`, `parse`, `evaluate`/`judge` and `table`, and each does a different job. The three built-in tamper routes in `spec._tamper` differ in what they actually do (2 to 6 lines each), so a table of route specs would cost about what it saves. No class has a single implementation, no wrapper only renames something, and no config value is never varied.

**Proposed cuts (src):**
- `spec.py:parse` | ABSTRACTION | handle invalid and partial in one loop: `for k in ("invalid","partial"): if k in checks: attempts.append(_attempt(k, k, checks[k], base))` | ~2 lines | both attempts are still parsed and type-checked the same way.
- `run.py:_first_line` | ABSTRACTION | fold it into `_error`, its only caller (`limit` is never changed) | ~3 lines | redaction still runs before the cut, and the short-target fallback is unchanged.
- `cli.py` module docstring | DELETION | shrink it to the one usage line | ~7 lines | it repeats the README's exit-code table and is out of date: it leaves out the environment-error and sample-differed cases that also exit 3.
- `run.py:__all__` | DELETION | delete it; `__init__` already imports names explicitly | ~1 line | the public API is unchanged.

**Total: ~13 lines, about 1.6% of src.** That is under 10%, so this is recorded and not applied.

**Self-compat (kept).** `spec._options` still accepts `sample` as an older name for `sample_id` (~4 lines plus a `KEYS` entry). It reads the project's own earlier checks-file format, but the README states the alias explicitly, so it stays. It could be cut, together with the README phrase, only if no published checks file uses `sample`.

**KEPT, and why:**
- `WORDS` and the hand-rolled float read in `_score`: the comment says Inspect's `value_to_float` would turn an unreadable value into a silent 0.
- `KNOWN_CREDENTIALS`: it overlaps the regex, but it covers names that are neither in the environment nor in the current directory's `.env`. I can't tell whether it's load-bearing, so I kept it.
- `combine([])` guard: tested by f15, and reachable from the API.
- `except SpecError: raise` in `check_task`: needed so that `except Exception` does not swallow it.
- `_sandbox_paths`, `inside`, `FORGED`: guards.
- `cli._finite`: `json` has no hook for non-finite floats.
- `judge` raising on an unknown kind: an invariant.
- verdict.py: nothing worth changing.

**Dead code (tests only; src has none):**
- `tests/tasks/toy.py:slow` scorer: defined and never used (~7 lines).
- `tests/tasks/toy.py:shuffled_noid_qa`: no test or checks.yaml uses it (~4 lines). With it gone, the `ids` parameter of `_fifty` is always True (~1 more line).

**Round-named tests:** `test_review1.py` (348 lines), `test_review2.py` (179) and `test_review3.py` (125), 652 lines in all. Duplication in them:
- `TOY`, `QA` and `statuses` are defined in all three. `test_planted` has its own `status`, `test_cli` and `test_planted` re-derive `TASKS`, and `test_cli.cli` duplicates `conftest.run_cli`. Moving these into conftest saves ~15 lines.
- `test_f12_a_signal_leaves_no_temp_dir…` is a strict subset of `test_r2_6_a_signal_runs_sandbox_cleanup…`: same steps, and r2_6 also asserts the cleanup log. Deleting f12 plus its `slow_qa` and `slow` fixtures saves ~34 lines.
- `test_f11_edit_routes_refuse…` and `test_r2_7_edit_routes_refuse_parent_components` have the same body. Merging their path lists saves ~5 lines.
- `test_r3_3` is covered by `test_r3c_2` (a superset of its scores) and by the partial rows of r2_1, so it can go (~7 lines).
- The "write `--json` to tmp, run the CLI, load `[0]`" pattern appears about 10 times. A conftest `cli_json` helper saves ~12 lines.
- Test-side total: ~80 lines, about 12% of the round files.

**Reorganisation cost.** Moving the ~65 tests from the three round files into files named by behaviour (spec refusals, sentinel, credentials, redaction, signals, sample pinning, exit codes), and keeping each finding id as a comment, is a pure move. It's roughly an hour of work plus one suite run on lid. The only thing that refers to the round file names is the frozen receipt `results/freeze-db56a8e-suite.txt`, which stays valid as history at its own sha. The cost of keeping things as they are is that the file names describe the review history rather than behaviour. Nothing functional is lost either way.