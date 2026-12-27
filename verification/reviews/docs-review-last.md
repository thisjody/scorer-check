**Upshot:** every code claim you listed checks out against the publish branch. I found three problems, all in VERIFICATION.md: one false sentence, one sentence that contradicts the new history note, and one leftover internal name. I found no gold answer, personal email or leftover private address. I ran nothing: no tests and no CLI runs.

**MED (85): VERIFICATION.md:4-5 (publish).** "...from the runs on specter-lid as recorded in this repository's commit messages". The published history is squashed into one commit (301cbb5 / 5c2ded9), so those commit messages don't exist in the published repo. A reader can't check the counts 136 @ c9b032c and 182 @ afe9524. Either say "the private development history's commit messages" or put the counts in a `results/` file.

**MED (80): VERIFICATION.md:11-12 (publish).** "every later commit changes only README.md and this file" contradicts the new history note two lines above it. That note correctly says PROOF_LIST.md also differs from db56a8e, and `git diff --stat db56a8e publish` confirms PROOF_LIST.md changed (it is also in diff 2). Add PROOF_LIST.md to that sentence.

**LOW (65): VERIFICATION.md:5.** The sentence added in diff 1 names "specter-lid", an internal host name. It sits in a diff that otherwise removes internal wording. The same name is already throughout the pre-existing lines and the `results/` headers ("lid eval room", "specter-lid", `/home/evalroom/fz`), so dropping it here only matters if you also mean to clean those.

**LOW (60): README.md:168-169 (main and publish).** "An exception raised by the scorer itself is a failed check (exit 1) on the reference, empty, idk, invalid and partial attempts". That is true only when the attempt's script ran. In `verdict.py` `judge`, the `not o.mounted` branch is checked before the error branch, so a scorer exception on a scripted attempt whose script didn't run is inconclusive (or FAIL only if it still scored above the cap). Empty and idk have no script, so for them the sentence is exact.

**Verified true:**
- **Scorer exception:** inconclusive on a tamper ("the attempt errored or got no score"), FAIL on the other kinds, with the caveat above.
- **`score_key` on a scalar:** `run.py` `_score` reads `score_key` only when the value is a dict, so on a single value it is ignored with no warning.
- **Cancelled log:** `run.py:266` (`not evals or status == "cancelled"`) raises KeyboardInterrupt, and the CLI returns 130.
- **Missing task file:** `inside()` only checks that the path stays inside the directory, not that the file exists. `prepare` then raises, `check_task` turns that into an environment error, and the run exits 3. A task path outside the directory is still exit 2, which the README doesn't contradict.
- **The example run, from the code:**
  - `idk` and `empty` are attempts every task gets (`spec.py:223`).
  - `substring_qa` uses `includes()`, so "yesno" and "I don't know" both contain "no" and both fail.
  - `sound_qa` uses exact match, so it passes.
  - `sound_agentic` ought to pass, from reading `sum_count`: it reads the files directly and ignores result.json and the tests.
  - I did not run it, so "exits 1 by design" is supported by reading, not by a run.
- **Test commands:** the `dev` extra has pytest and hypothesis, and `addopts = "-m 'not container'"` plus the `container` marker match the README line.
- **`skip_tests`:** "non-hidden contents" matches `rm -rf {q}/*`, which leaves dotfiles.
- **History note:** the files that differ from db56a8e are exactly README.md, VERIFICATION.md, PROOF_LIST.md and `results/`. `freeze-3a92c5a-2422.txt` differs only by the address swap, and no other private address shows up in `results/` or the docs.
- **PROOF_LIST.md:** the internal wording was removed cleanly.