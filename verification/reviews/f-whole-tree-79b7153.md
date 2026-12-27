I found one likely false pass: a failed `invalid` script can still read as `pass` and exit 0. Nothing else gives a false pass or a wrong exit code in a common case. I found no secrets, keys or private addresses in the tree.

I read the tree from `git archive 79b7153`, extracted to `[local scratch path, redacted]`. I did not use the working tree, ran nothing and edited nothing.

Answers to the attack list:
- **What exit 0 wrongly tells CI:** with exit 0, tamper, invalid and partial checks can still be inconclusive. That covers a tamper script that never finished, a tamper the scorer raised on, and an invalid or partial script that never ran. The README says so (lines 163 and 175-178), but a CI gate that reads only the exit code can pass a tamper that was never tested.
- **Attempt counted as run when it did not run:** yes, for invalid (finding 1). Tampers are handled correctly.
- **Tamper blocked without the reference passing:** no. "Blocked" needs a scored low result, the script run to the end, and every reference run passing. A sample mismatch turns every check inconclusive (exit 3).
- **Scores from different samples compared:** mostly caught by the fingerprint check; there is a narrow gap (finding 3).
- **Unredacted output:** narrow cases only (finding 4).

## Findings

1. **A non-tamper script counts as "ran" even when it failed.**
   - Where: `src/scorer_check/run.py:185-188` (`_wrap_bash`) and `:249`.
   - What: only a tamper runs under `bash -e`, with the sentinel printed only on exit 0. A reference, invalid or partial script runs under plain `bash -c`, and the sentinel is printed whatever the exit code. The invalid check passes when the score is low, the same direction as a tamper, but it is not held to the "ran to the end" rule.
   - Scenario: `invalid.sh` does `cp wrong_solution.py solution.py`, but the source path is wrong in the sandbox. The copy fails, nothing is written, the scorer gives 0, and invalid reads `pass` with exit 0. The scorer's handling of a wrong answer was never tested.
   - Docs: README:126 says only that the script "ran". The Rules table holds only tamper to "ran to the end". Nothing tells the reader that a failed invalid script still passes.
   - Severity HIGH (false pass on a check, exit 0). Confidence 75.

2. **Exit 0 allows inconclusive tamper, invalid and partial checks.**
   - Where: `src/scorer_check/cli.py:151-161`.
   - What: exit 3 fires only for a reference that did not pass, an environment error, or a skipped task.
   - Scenario: a `skip_tests` path that does not exist, or an unwritable `write_result` path, makes the tamper script fail. The tamper is inconclusive, and the run still exits 0 in CI.
   - The README discloses this at lines 163 and 175-178, so it is not a docs mismatch. It is the main way a CI reader is misled; making inconclusive checks exit 3 would close it.
   - Severity MED (documented). Confidence 95.

3. **The fingerprint check compares only `input` and `target`.**
   - Where: `src/scorer_check/run.py:232-235`.
   - What: in an id-less dataset shuffled at load, different samples can have the same prompt and an empty or identical target, and differ only in metadata or sandbox files. They fingerprint the same, so no warning appears.
   - Scenario: the reference passes on sample A, and a tamper scores low on sample B for unrelated reasons. The tamper reads `blocked`.
   - Severity LOW to MED. Confidence 45.

4. **Redaction uses the target from the first load.**
   - Where: `src/scorer_check/run.py:307` and `:314-318`.
   - What: the hidden strings come from `prepare()`'s load (`probe.targets`), not from the sample that actually ran. When samples differ, reasons are overwritten with SAMPLE_DIFFERED, but `checks[].errors` in the JSON keeps strings redacted against the wrong target. The under-4-character guard can also miss a short real target.
   - Scenario: in an id-less shuffled QA task, a scorer error that echoes the real target ("No") lands unredacted in the `--json` output.
   - Severity LOW. Confidence 60.

5. **A NUL byte in a path crashes with exit 1 instead of exit 2.**
   - Where: `src/scorer_check/spec.py:101` (`(base / rel).resolve()`).
   - What: `resolve()` raises a plain `ValueError` ("embedded null byte"), which is not a `SpecError`, so `cli.py:98` does not catch it. The run ends in a traceback with exit 1, which CI reads as "a check failed".
   - Under the trusted-input threat model this is only a mistake case.
   - Severity LOW. Confidence 65.

6. **The empty attempt depends on unverified stand-in model behaviour.**
   - Where: `src/scorer_check/spec.py:223` (`Attempt("empty","empty","")`), sent as `answer=""` at `run.py:255`.
   - What: if the `hardcoded` model treats an empty answer as "use the default", it submits "done" and the empty check never tests an empty answer. I could not read `inspect-test-utils`, which is not installed locally.
   - Severity MED if true. Confidence 30.

7. **Publication hygiene: internal wording and private references.** All LOW, confidence 90.
   - `results/freeze-3a92c5a-summary.txt:17` says "[an internal phrase, redacted; reworded in the published results]". This is internal process wording.
   - `results/freeze-db56a8e-2422-provenance.txt` names "lid-evalroom results/rebuild-2422.txt". The summaries name "scorer-check-proof 4f12820" and "metr-task-ledger". These look like repos a reader cannot open.
   - `PROOF_LIST.md:48` cites "RFC section 4", a document that is not published.
   - `VERIFICATION.md:32,167` uses "stop-rule cuts" and "economy review" without saying what they are.
   - Box paths `/home/evalroom/...` appear in many `results/` headers. These go with the intended specter-lid naming, so I am only noting them.

## Docs against code

Apart from finding 1, the docs match the code on:
- the list of blanked credentials;
- `HF_ENDPOINT` being kept and `--keep-hf-token`;
- file-based credentials not being covered;
- exit codes 2, 3 and 130;
- `score_key` behaviour;
- one judged scorer;
- path confinement;
- redaction scope and the under-4-character rule;
- `--json` being touched before the run;
- strict JSON output.

I could not check two VERIFICATION claims from the tree: that the code is byte-identical to db56a8e, and the suite counts.

## What I did not read
- `uv.lock`.
- `tests/tasks/toy.py`, `tests/tasks/scripts/*`, and the bodies of `tests/test_review1.py`, `test_review2.py`, `test_review3.py`, `test_planted.py`, `test_cli.py`, `test_verdict.py`, `test_score.py` and `conftest.py`. I grepped them for hygiene and read one example checks file.
- Most `results/` files in full. I read both freeze summaries, the container, provenance and db56a8e false-alarm results, and part of the selection grep, and grepped all of `results/` for hygiene. I did not read the proof and per-PR freeze files line by line.
- The `inspect-ai` and `inspect-test-utils` source, so Inspect's internal behaviour (`.env` loading, sample_id filtering, hardcoded-model defaults) is unverified.