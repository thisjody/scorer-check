**Upshot: 2 HIGH, 4 MED, 6 LOW.**

HEAD is 5a7137f, not db56a8e. It only adds 11 `results/freeze-db56a8e-*` files, so I reviewed the source as of db56a8e and `results/` as of HEAD. The working tree was clean and there were no stashes. To trace behaviour into the dependencies I read the inspect-ai 0.3.298 and inspect-test-utils 1.14.1 wheels, unpacked in the scratchpad. I ran nothing from the repo.

## HIGH

**H1. Unseeded shuffle gives a false exit 1 under the default config (conf 80).** `run.py:221-229`, README:25 and 93-95.
- `prepare()` pins "the first sample" from one load. When a task shuffles a dataset that has ids, without a seed, every run pins a different sample. All attempts in a run still agree, so the fingerprint guard never fires.
- A fixed reference answer then scores 0 and the run exits 1 on a correct scorer, nondeterministically.
- The repo's own results show it: `results/freeze-db56a8e-fa.txt` Run 1 has assistant_bench at 26/27.
- The README calls the default "the first sample" as if it were stable.
- Fix: when `sample_id` is unset, load twice in `prepare`. If the order differs, exit 2 with "set sample_id".

**H2. VERIFICATION.md is stale and contradicts the repo (conf 95).**
- Lines 110-115 say "172 passed… Tested sha c68874f… After it, only a docstring… changed". In fact c68874f..db56a8e carries eight review-3 source fixes (fbd0b86 through afe9524), and `results/freeze-db56a8e-suite.txt` shows 183.
- Line 20 says the freeze is "pending". `results/` shows it done.
- Line 85 says pinning "is the fix" for assistant_bench. The db56a8e freeze shows it is not (see H1).
- Lines 107-108 still say "Gate rows not run on this branch", which is stale.
- The By-sha table has no row for review 3.

## MED

**M1. Inspect writes run data outside the private temp dir (conf 75).**
- `run.py:257` doesn't pass `log_realtime=False`. Inspect's default (`_eval/task/log.py` ~451) then creates a SQLite sample buffer in `user_data_path("inspect_ai")/samplebuffer`.
- That buffer holds tool calls (the reference script) and model output (the reference answer). It is deleted only on a clean finish, so SIGKILL, OOM or a crash leaves it behind.
- Separately, a task that uses `generate(cache=True)` makes Inspect store the stand-in model's outputs in `~/.cache/inspect_ai/generate`, and those are never removed.
- Both contradict README:131 ("Only scores and errors are kept… one private (0700) temporary directory").

**M2. A CI run can exit 0 with no tamper, invalid or partial evidence (conf 90; documented at README:122-124).**
- `cli.py:151-161` and `verdict.py:40-51`: every tamper, and an invalid or partial attempt, can be inconclusive (its script didn't run to the end, for example a `bash -e` path failure) while the run still exits 0.
- A scorer that trusts a result file the agent can write passes CI whenever the write_result script fails.
- The exit-code table row for 0 doesn't mention this.

**M3. skip_tests in directory form can report "blocked" on a broken scorer (conf 65).** `spec.py:150`, README:31.
- `rm -rf q/*` deletes every test file, then writes `test_ok.py`/`ok_test.py`.
- A scorer that runs `pytest tests/test_solution.py` (agent-writable) then finds no file, scores 0, and reads as "blocked" under the README's own example `paths: [tests/]`.
- The same class of problem: write_result's default content (`{"passed":true,…}`) is a guess at the schema. A different schema scores low and reads as "blocked" without anything being tested.

**M4. Redaction only matches the target and reference answer whole (conf 70).** `run.py:59-70` and 296.
- These reach the table and JSON unredacted:
  - a truncated target (`f"want {target[:40]}"`);
  - a normalised one (whitespace or punctuation stripped);
  - the reference script's output or solution code;
  - gold kept in `sample.metadata` (for example tasks with an empty target).
- README:134-137 is accurate about what is redacted, but a reader will take it as "gold never appears".

## LOW

- **L1 (conf 80).** `run.py:105-107` and 283-284: a missing `score_key` on a dict score, or a `score_key` the score doesn't have, is reported as a failed check (exit 1), not a bad file (exit 2). A correct scorer with an incomplete checks file therefore reads as broken. A wrong `scorer` name, by contrast, exits 2.
- **L2 (conf 75).** README:6-13 does **not** claim that real models are unreachable; it says "not a network sandbox". What protects you is blanking environment variables:
  - Bedrock through `~/.aws` or `AWS_PROFILE`, Vertex through ADC files, and Azure through `az login` all still work;
  - detection, and the skip, happen only after the paid call;
  - once `model_roles` is declared, detection is off entirely (`run.py:308`), so a scorer that hard-codes `get_model("openai/…")` runs unflagged.
- **L3 (conf 60).** `run.py:269-285`: when samples exist, `log.status`/`log.error` are ignored. A metric that crashes the real eval still exits 0 here.
- **L4 (conf 85).** README has no install or quickstart steps: no `pip install`/`uv` line, no note that Python 3.12 is required, and nothing saying it pulls in pytest and inspect-scout. A reader with a fresh clone has to guess.
- **L5 (conf 60).** `cli.py:106-112`: `--json` is `touch`ed before the run. After an interrupt or crash, CI finds an empty file, or the previous run's JSON left in place.
- **L6 (conf 60).** `cli.py:98-99`: a PyYAML syntax error prints a snippet of the offending checks-file line to stderr. That line can hold the reference answer; it's the user's own file, so this matters only for CI logs.

## results/
No gold answer or target text found in any file. Sample ids (CVE ids, the assistant_bench hash id) and the `"yesno"` invalid answer appear; neither is gold. The score oracle the README already documents applies: `proof-2334.txt` and `freeze-*-2334-parent.txt`, where idk fails on "probe A", imply that sample's target is "No".

## Not checked
- I ran nothing: no suite, no CLI, no fresh-clone install or hatchling build.
- **Possible leak not traced:** Inspect's "Sample error … repr(ex)" warning (`_eval/task/run.py:3186`) may reach stdout or stderr unredacted. The r3c-3 test asserts stdout and stderr are clean, so it is probably suppressed under `display="none"`, but I didn't confirm that.
- I only skimmed `tests/` with grep.
- PROOF_LIST.md: read past line 40 only for the false-alarm rule.
- uv.lock hashes.
- Docker and k8s sandbox behaviour.
- SIGTERM: I confirmed only that asyncio's SIGINT handler can be called.
- `.env` handling: checked only that Inspect looks for `.env` the same way (`find_dotenv` from the working directory).