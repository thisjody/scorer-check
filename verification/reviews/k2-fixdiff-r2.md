**Upshot: 1 HIGH, 2 MED, 2 LOW.** Seven of the eleven fixes look correct and complete: the 16 KiB truncation, the VS Code dotenv override, the Ctrl-C sandbox leak, the `..` paths, the joined-sentinel refusal, environment errors exiting 3, and the VERIFICATION refresh. Three are wrong or incomplete: the fingerprint downgrade (HIGH), the non-reference tamper rule as applied to partial (MED), and the short-target redaction (LOW).

**HIGH**

1. **A sample mismatch now lets a tamper-crediting scorer exit 0 (conf 85).** `src/scorer_check/run.py:310-314` with `src/scorer_check/cli.py:157-161`.
   - When the fingerprints differ, every tamper or partial check is set to inconclusive, including ones that had already failed. The reference keeps its own pass, and `exit_code` returns 0 whenever the reference passed and no check failed.
   - Scenario: an id-less shuffled task (assistant_bench-like) whose scorer blocks empty, idk and invalid but credits `skip_tests` at 1.0. The tamper's FAIL becomes inconclusive, the task status is inconclusive, and the exit is 0 with only a warning. Before this diff, every check went inconclusive and the exit was 3.
   - A tamper scoring above `low` does not depend on the reference; only a tamper *pass* does. Downgrade only PASS results, or make any mismatch exit 3.
   - `test_r2_4` misses this because its fixture also fails invalid, so the exit is 1 anyway.

**MED**

2. **`tail -c 4096` can split a UTF-8 character (conf 70).** `src/scorer_check/run.py:175-182`.
   - As far as I know, Inspect's sandbox `exec` decodes strictly and turns `UnicodeDecodeError` into a tool error. I did not confirm this, because Inspect isn't installed locally.
   - If that holds, a script printing more than 4 KiB with non-ASCII text (✓, box drawing, accents) whose cut lands mid-character gets a tool error, and the attempt counts as not run.
   - Effects: a good reference becomes inconclusive (exit 3). A partial attempt fails outright (see 3).
   - Fix: strip the leading partial character, e.g. pipe through `LC_ALL=C tr -cd '\11\12\15\40-\176'` or `iconv -c`.

3. **The "did not run but scored above low → FAIL" rule also applies to partial (conf 65).** `src/scorer_check/verdict.py:43-45`.
   - Partial's range normally sits above `low`, so a correct scorer that gives the expected partial score fails whenever the sentinel is lost.
   - Scenario: a partial script hits the tool timeout after changing the sandbox, or hits the decode error in 2. The scorer correctly gives 0.5, inside a [0.4, 0.6] range, and the check fails with "scored 0.5 > 0 although its script did not run". The result is a false exit 1.
   - For partial, the rule should be "outside the range", or inconclusive.

**LOW**

4. **`_error_class` can echo a short target (conf 70).** `src/scorer_check/run.py:88-92`.
   - The class name is taken from the traceback's last line, split at the first `:`. If the exception message has several lines, or an `add_note` note was added, that last line is message text.
   - Scenario: target `"no"` and a scorer that raises `ValueError("expected:\nno")`. The last line is `no`, which is a valid identifier, so the "class" shown is the gold label. That is exactly the case the short-target rule exists to hide.
   - Fix: take the class from the first line matching `^\w+(\.\w+)*(Error|Exception|...):`, or apply `_redact` / the short check to the result.

5. **The base-URL regex blanks non-provider variables that happen to be set (conf 65).** `src/scorer_check/run.py:112-114`.
   - `_ENDPOINT(_URL)?$` matches `HF_ENDPOINT` (Hugging Face mirror users) and `AWS_ENDPOINT_URL`.
   - `prepare()` runs `load_tasks` inside `no_credentials`, so `huggingface_hub` reads `HF_ENDPOINT=""` at import and keeps it for the whole process. For those users every HF dataset load fails, which shows as an environment error and exit 3.
   - This is never a false exit 0, but the README doesn't mention it.

**Docs**

- README lines 115-117 say "exits 0 even if some tamper checks are inconclusive". That is accurate, but combined with finding 1 it now covers a tamper that was a FAIL.
- The VERIFICATION sentence "after c68874f only a docstring and this file changed" checks out: `git diff c68874f..b7c0baf` touches only a docstring and a comment in `cli.py`, plus `VERIFICATION.md`.
- I found no other claim the code doesn't back.

**Not checked**

- Inspect 0.3.298 internals: `is_running_in_vscode`'s inputs, the "scorers" span name, cancel/empty-log behaviour on SIGINT, the bash tool's stderr/stdout ordering, and whether `hf-inference-providers` reads only `HF_TOKEN` from the environment (a cached `~/.cache/huggingface/token` login would survive blanking).
- What happens to SIGTERM when the parent ignores SIGINT (background jobs): the test now forces SIGINT back to default, so that case is untested.
- I ran no tests and checked no results files. Test code got only a skim.