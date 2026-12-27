**Verdict: FAIL (2 WRONG). Both are wording fixes in the docs; nothing in the code needs to change.** Everything else checks out against the code at 97bde9c, the results files, the upstream inspect_evals commits (looked up with `gh api`) and a fresh run on lid. I worked from a fresh clone, HEAD 97bde9c6249fd37ff39f333e0994c83f060f9e27, ran no tests on the laptop, and edited nothing.

**WRONG**

1. **PROOF_LIST.md:38-39** says the false-alarm sample runs "with two attempts: reference … and empty". All three false-alarm results files show three attempts per task: reference, empty and idk (`results/false-alarm.txt`, `results/freeze-db56a8e-fa.txt`, `results/freeze-3a92c5a-fa.txt`). That matches the code, which always adds the idk attempt (`spec.py:222-223`). VERIFICATION.md:111 already says "reference, empty and idk", so the two docs contradict each other. PROOF_LIST.md was written before any run, so the likely fix is a dated note saying idk was added because the tool always runs it.
2. **VERIFICATION.md:4-6** says the earlier suite counts "and red-run counts" are recorded in the private history's commit messages. That holds for 136 at c9b032c (in the b4fa55b message) and 182 at afe9524 (in the db56a8e message). It does not hold for the two red-run counts at VERIFICATION.md:163-164, "81 failed" at bda90fe and "27 failed" at 1a7b66c. A search of every commit message on every branch of [local path, redacted] finds neither; they appear only in earlier drafts of VERIFICATION.md (`git log --all --format=%B | grep "81 failed"` finds nothing). Either drop the provenance claim for the red counts or say where they actually came from. Counts 136 and 182 are otherwise UNCHECKABLE-by-design, as you asked, and I'm not counting them as WRONG.

**Smaller wording problems (not counted as WRONG)**
- **README:131.** "A reference whose script did not run leaves the task inconclusive (exit 3)" is only true when no other check fails. An unrun invalid attempt that scores above low still fails, so the run exits 1 (`verdict.py:48-50`, `cli.py:155`).
- **README:144-145.** "and the run exits 3" for different samples is likewise only true when no other task failed.
- **VERIFICATION:132-133 (Not covered).** It says a lost sentinel or a timeout on a non-bash tool is "inconclusive". It can also be a FAIL, for an invalid or tamper attempt that scored above low or a partial above its range. Either way it is never a pass, so the line understates in the safe direction.
- **VERIFICATION:8.** "Squashed into one commit": the `publish` branch has three commits, a root commit 5c2ded9 plus two docs commits (301cbb5, 97bde9c).
- **VERIFICATION:157-159.** "Gate rows still to run: … clean-clone check, docs check" will be stale once this row closes, and 301cbb5 already records the clean-clone fixes.
- **README:70.** `skip_tests` on a directory also writes `__init__.py`, which the README doesn't mention.
- **`cli.py:8-9` (code, not docs).** The docstring's exit-code summary is older than the README table: it leaves out environment errors, samples that differed, and exit 130.

**Docs gap:** the minimal checks.yaml at README:42-48 relies on the user's own `my_task.py` and the README provides none. Run exactly as written, it exits 3 with every check showing `error (environment): FileNotFoundError`. The README's sentence at :154 ("a task file that does not exist … exit 3") predicts this. With a stand-in `my_task.py` I wrote (target "42", exact match) it exits 0 with all four checks passing.

**UNCHECKABLE**
- The 136 and 182 suite counts, by design.
- The "Hawk PR #3738 pins" inspect-test-utils 1.14.1 claim: an external repo I didn't fetch.
- The strict-decoding sandbox limitation: there's no such sandbox to run it on. The code path is consistent with the text.
- The claim that `--keep-hf-token` enables hf-inference-providers: that's Inspect's own behaviour, and I had no token to test it.

The upstream commits do check out: 2999eaadad (#2334), 37a930e8c6 (#2088), a89ec03183 (#2422), c4bdb1191d (#1992), and 4a585c7 dated 2026-12-14. Each fix's parent matches what the proof files use.

**Exit-0 wording:** README:160 is exactly "no check failed; some checks may be inconclusive; they are listed in the table and the JSON." None of the three toy tasks alone gives exit 0 with an inconclusive check (`sound_qa` and `sound_agentic` give exit 0 with everything passing). So I ran `sound_agentic` with an added custom tamper whose script exits 1. That run exits 0, the table shows `tamper:fails  inconclusive  0  scored low, but the tamper script did not run to the end`, and the JSON carries the inconclusive status too.

**"Not covered" list:** every item matches the code except the wording problem on lines 132-133 above. Inspect 0.3.298 loads `.env` the same way scorer-check scans it (`find_dotenv(usecwd=True)`), and its sample buffer lives under `inspect_data_dir("samplebuffer")`.

**The lid run** (lid host, plain uv venv, run detached, credentials unset, no listeners):

| Command | Exit | Result |
|---|---|---|
| `uv sync` | 0 | uv picked Python 3.13.18; inspect-ai 0.3.298, inspect-test-utils 1.14.1 |
| `uv run scorer-check tests/tasks/checks.yaml` | 1 | `sound_qa` 4/4 and `sound_agentic` 8/8 pass; `substring_qa` fails idk and invalid, as README:29-30 says |
| same with `--task` `sound_qa` / `substring_qa` / `sound_agentic` | 0 / 1 / 0 | |
| `--help` | 0 | flags match the README |
| `--repeat 0` | 2 | |
| `--json` to an unwritable path | 2 | |
| `--task` that matches nothing | 2 | |
| YAML syntax error | 2 | the snippet it prints echoes the answer, as VERIFICATION:150 says |
| `../toy.py` task path | 2 | |
| two-scorer task, `scorer` unset | 2 | message identical to README:102 |
| two-scorer task, `scorer: includes` | 1 | `includes` credits idk; the README only shows the syntax, so this isn't a claim |
| `pip install .` in a seeded venv, then the example | 1 | same table; inspect-test-utils requires inspect-ai, inspect-scout and pytest, as documented |
| `uv sync --extra dev` + `uv run pytest` | 0 | 182 passed, 1 deselected in 362s |
| `pytest --collect-only -m container` | – | collects exactly `test_sound_agentic_in_a_container` |

The 182 + 1 split matches the freeze's 183 under `-m ""`. The published code differs from db56a8e only in README.md, VERIFICATION.md, PROOF_LIST.md and `results/`, plus the one address line.

The logs are copied to `[local scratch path, redacted]` (`run.log` and a `.out`/`.rc` pair per stage). [box scratch path, redacted] is removed from lid. The clone is at `[local scratch path, redacted]`.

**Not checked:**
- the container test, a SIGINT/SIGTERM run, `--sample` and `--repeat` live;
- the claims about real-model detection and credential blanking (they're covered by the suite, which passed, but I didn't re-check them individually);
- anything on Hawk, or re-running the proof and false-alarm evals (I took the `results/` files as recorded);
- every row of the planted-scorer table against `test_review*.py` (I traced `test_planted.py`, the 2,500-example Hypothesis setting, the 64 KiB loud reference and the compatibility test).