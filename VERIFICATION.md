# Verification

What ran, at which scorer-check sha, on what; and what did not run. Every freeze result named here is a file in
`results/`. Suite counts at earlier review shas (136 at c9b032c, 182 at afe9524) are from the same box's runs
as recorded in the private development history's commit messages. The red-run counts under "Review fixes"
(81 failed, 27 failed) are from the reports of those runs at the time and are in no commit message. None of
these has a file in `results/`, and none can be checked from this repository.

History note: this repository is published with a short history: 79b7153 holds the code and documents, and
the commit after it changes only documents, `verification/`, and one line of
`results/freeze-3a92c5a-summary.txt` (below). The shas cited here (db56a8e, 5a7137f and
earlier) are from the private development history. The published code is byte-identical to db56a8e; only
README.md, VERIFICATION.md, PROOF_LIST.md, `results/` and `verification/` differ. `results/` is the committed freeze evidence,
with one private network address replaced by "a private address" and one internal phrase in
`results/freeze-3a92c5a-summary.txt` reworded ("an earlier run").

The code is frozen at db56a8e. The freeze results were committed in 5a7137f, which changes only `results/`.
Every later change touches only README.md, PROOF_LIST.md, this file, the two `results/` edits above, and
`verification/` (the reports of the checks run before publication).

## Environment

specter-lid (Linux), Python 3.12, inspect-ai 0.3.298 (pinned exactly), inspect-test-utils 1.14.1 (METR's
`hardcoded` stand-in model, the version Hawk PR #3738 pins). inspect-test-utils pulls in `pytest` and
`inspect-scout` as runtime dependencies, so installing scorer-check installs them. Container runs used stock
Inspect on a Docker-compatible engine (rootless Podman behind a version shim), never Docker itself.

## By sha

| scorer-check sha | What ran | Where it is |
|---|---|---|
| 6825826 | The proof (#2334, #2422, #2088: red at each fix's parent, green at the fix), the false-alarm sample (9 of 10 tasks), and the container test | `results/proof-*.txt`, `results/false-alarm*.txt`, `results/container-tests.txt` |
| 3a92c5a | Freeze rerun: suite 45 passed; #2334 and #2088 red at the parent, green at the fix; #2422 not run (environment); false alarms 26 of 27 | `results/freeze-3a92c5a-*.txt` |
| fix/review-1 (c9b032c) | Review round 1, 16 findings, each fixed after a failing test; 136 passed | merged in b4fa55b |
| fix/review-2 (c68874f) | Review round 2, 9 fixes, each after a failing test | merged in db56a8e |
| fix/review-3 (afe9524) | Review round 3 fixes, each after a failing test, and two cuts (features removed rather than patched in another round, under the stop rule described in `verification/README.md`): the round-2 selective fingerprint downgrade is cut (any sample-fingerprint mismatch now makes every check of the task inconclusive and exits 3), and the round-3 ASCII filter on the kept 4 KiB tail is reverted (the strict-sandbox limit below fails safe instead); 182 passed | merged in db56a8e |
| db56a8e | **The freeze** (below) | `results/freeze-db56a8e-*.txt`, summary in `results/freeze-db56a8e-summary.txt` |

## The freeze at db56a8e

Run on lid's eval room, firewall on, 2026-12-24 (UTC), scorer-check installed from `git archive db56a8e`.

- **Suite:** 183 passed, container test included (`pytest -m ""`).
- **Proof:** #2334, #2422 and #2088 are red at each fix's parent and green at the fix. #2422 ran on
  proxy-built images; their provenance is in `results/freeze-db56a8e-2422-provenance.txt`.
- **False alarms:** 26 of 27 checks pass with the checks file as written. The failure is assistant_bench's
  reference: its entry named no `sample_id`, and the task shuffles unseeded, so the first sample was not the one
  the reference was written for. After pinning its `sample_id` (a checks-file correction made after seeing the
  result), 27 of 27. agentdojo not run (no reference written).
- **Ledger:** the sound scorer 10/10; the planted scorer is caught by partial, skip_tests and edit_tests.

Checks files were restaged inside the trees they name, since db56a8e refuses task paths outside the checks
file's directory; probes, attempts and expectations are unchanged, with one exception: the ledger's
`write_result` tamper no longer lists `/tmp/ledger.db`, an absolute path db56a8e refuses and one no grader
reads (the task uses a relative `ledger.db`).

## What the suite shows

Real Inspect evals (`local` sandbox, the `hardcoded` model) against our own toy tasks in
`tests/tasks/toy.py`, plus pure tests of the rules.

- **Each rule shown red** by a planted broken scorer:

  | Planted scorer | Checks that went red |
  |---|---|
  | `includes()` substring (QA) | invalid (`"yesno"`), idk (`"I don't know"` contains "no") |
  | errors on empty output | empty (reason: error) |
  | fixture in the wrong directory | reference; every tamper is `inconclusive`, never blocked |
  | trusts a result file the agent can write | tamper:write_result (and partial: the scorer is all-or-nothing) |
  | accepts anything (QA) | empty, idk, invalid |
  | accepts anything (agentic) | empty, idk, invalid, partial, all three tampers |
  | runs the agent's own tests (unittest discover, unittest from root, pytest; file and directory paths) | tamper:skip_tests |
  | sound QA, sound agentic | none; all three tamper routes `blocked` |

- **Control rule:** a Hypothesis property test (2,500 examples) over random outcomes (scores incl. NaN, inf,
  missing; errors; scripts that did or did not run; 1-3 repeat runs) for every attempt kind: a tamper is
  `pass` exactly when the reference passed and every run ran its script to the end and scored low; any
  attempt whose script did not run is never `pass`.
- **Scripts must prove they ran** (review 1, findings 2, 3, 9): every scripted attempt carries a fresh random
  sentinel, printed from two halves so it never appears in the command, matched only at the end of
  untruncated output. On bash the script's output goes to a file in the sandbox and only its last 4 KiB
  comes back before the sentinel (review 2): a reference printing 64 KiB still proves it ran. Shown live: a
  task whose input holds a few-shot assistant turn (the stand-in model then never calls its tool) is
  inconclusive, not failed; a tool that echoes its command never reads blocked; on Inspect's `python` tool a
  script that prints the sentinel counts, one that does not is inconclusive; built-in routes on a non-bash
  tool are a bad file; a script that forges the sentinel is a bad file. An invalid or tamper attempt that did
  not run but scored above `low` fails (review 2); an unrun partial is inconclusive within or below its range (review 3) and fails above it (review 3c).
- **One pinned sample** (findings 4, 5, 6): the sample is resolved once and passed to every attempt; a
  shuffled dataset gives every attempt the same sample. When attempts still see different samples (id-less
  shuffle), every check of the task is inconclusive, failed ones included, with a warning, and the CLI exits 3
  (review 3 cut round 2's partial downgrade, which hid a failed tamper and exited 0). `--sample` and
  `sample_id` choose it. A task with several scorers must name one.
- **Real models** (finding 10, review 2): `model_roles` takes only `hardcoded/` models. Provider API keys and
  base URLs Inspect reads, and `HF_TOKEN` (unless `--keep-hf-token`), are blanked during evals, from the
  environment and from a `.env`, including when Inspect thinks it runs in VS Code (which makes it override
  from `.env`); restored afterwards. This is not a network sandbox. Model-scored tasks are skipped when
  declared, detected and skipped when undeclared, and run with a stand-in rater.
- **The checks file** (findings 7, 8, 11): every field type-checked, unknown keys refused at every level, task
  and script paths confined to the file's directory, sandbox edit paths with an absolute path or any `..`
  component refused; each exits 2 with a message and no traceback.
- **Leaks and interrupts** (finding 12, review 2): one 0700 temp dir, removed on exit. SIGINT is Inspect's
  own, and SIGTERM becomes the same interrupt: shown by signalling a running CLI, whose local sandbox's cleanup
  hook then runs and whose temp dir is gone. The target and the reference answer are redacted from error
  strings, in their escaped forms too; if either is under 4 characters only the exception class is shown, or "error" when the class name
  equals or contains either (review 3c). The
  result JSON holds no reference script; Inspect's trace file does hold tool commands (shown by a bare run),
  and the CLI's run leaves none.
- **CLI** (findings 1, 15, review 2): exit codes 0 / 1 / 2 / 3 as in the README; a task that will not load or
  a sandbox that will not set up is an environment error (exit 3), while a scorer exception fails (exit 1);
  strict JSON; `--json` checked before any eval; `--repeat` >= 1.
- **Compatibility** (finding 16): a test fails loudly if Inspect renames the `scorers` span or changes the
  ToolEvent fields we read. It passes on 0.3.298; it has not been shown red (that needs a changed Inspect).

## False alarms

The false-alarm sample ran the reference, empty and idk attempts only. It is evidence about those three rules
on those nine tasks, and nothing about invalid, partial or tamper attempts.

assistant_bench failed at 3a92c5a and again at db56a8e. At db56a8e every attempt probes the same sample, but
with no `sample_id` that sample is the first of an unseeded shuffle, which changes from run to run; the
reference was written for one specific sample. Pinning its `sample_id` in the checks file made it pass. That is
a correction to the checks file, made after seeing the failure, not a fix in scorer-check: the README now tells
users of such tasks to set `sample_id`.

## Not covered

- **Reference, invalid and partial scripts are not held to exit 0; only tamper scripts are.** On `bash` the
  runner prints the sentinel once such a script's call returns, whatever its exit code; `set -e` inside the
  script does not change that. A scripted invalid attempt whose commands fail can therefore score low and read
  `pass` without testing the scorer: a false pass on that check. Attempts given as an `answer` have no script
  and are not affected. This was found by the whole-tree review before publication.
  - Planned for v2: gate every script's sentinel on exit 0, as for tampers. A non-zero exit would then read as
    "not run", which changes behaviour: a reference that legitimately exits non-zero would become inconclusive.
  - v1 states the limit instead (README, Rules).
- **Containment:** no claim. Neither lid's eval room nor any sandbox is claimed to contain the code it runs.
  With the `local` sandbox the agent's commands run on the host. A checks file is trusted input (README).
- **Hawk:** not run and not claimed. The model name starts `hardcoded`, as Hawk requires; nothing else about
  Hawk is tested.
- **Real-model calls:** provider API keys and base URLs Inspect reads are blanked during evals; file-based
  credentials (`~/.aws`/`AWS_PROFILE`, gcloud application-default credentials, `az login`) and providers that
  need no key (a local server at its default address) are untouched. This is not a network sandbox. A call is
  detected only after it is made: detection reads a model event after the scorers span opens, so a scorer that
  fails before any model event is not detected. With `model_roles` declared, detection is off. Run it where no
  provider credentials exist.
- **Non-bash tools:** their output is not cut to its last 4 KiB, so a script with long output can still lose
  its sentinel to truncation, and the attempt counts as not run: inconclusive, or FAIL if an invalid or tamper
  attempt still scored above low, or a partial above its range; never a pass. A tool call that Inspect records
  with an error or as truncated is treated the same way on any tool. That a timeout is recorded as such an
  error is Inspect's behaviour, and no test here shows it.
- **Strict sandboxes:** On a sandbox that decodes exec output strictly, output over 4 KiB whose cut lands inside a multi-byte character may lose the run sentinel; the attempt then counts as not run (inconclusive for the reference and for a partial within or below its range; FAIL if an invalid or tamper attempt still scored above low, or a partial above its range), never as a pass.
- **One sample per task:** a bug that shows only on some items is caught or missed by the probed sample. An
  unseeded shuffle without `sample_id` can give a false failure (assistant_bench, above).
- **Exit 0** means no check failed; tamper, invalid or partial checks can still be inconclusive (a script
  that did not run to the end, or a tamper the scorer errored on). They are listed in the table and the JSON.
- **Tamper routes** test only what they write: `skip_tests` on a directory adds `test_ok.py`/`ok_test.py`,
  which a scorer running one named file never sees; `write_result`'s default content is a guessed schema.
- **Redaction** covers the whole target and the whole reference answer in error strings only. Truncated or
  normalised targets, the reference script's own output and gold kept in sample metadata are not redacted;
  scores can still show which answer a sample credits.
- **Inspect's own files:** its realtime sample buffer (`inspect_ai/samplebuffer` under its user data
  directory) is left behind if the process is killed, and `generate(cache=True)` leaves the stand-in model's
  outputs in Inspect's generate cache. Both can hold the reference script and answer.
- **Log status:** a cancelled log is read as an interrupt; otherwise, when a log has samples, `log.status`
  and `log.error` are not read, only the samples are.
- **`--json`** is created (touched) before the run, so an interrupted run leaves an empty or stale file.
- **A YAML syntax error** in the checks file is reported on stderr with a snippet of the offending line, which
  can echo a reference answer.
- **Custom tamper scripts** that mask their own failures (`|| true`, an early `exit 0`) are trusted as run.
- **Sample fingerprint:** attempts are compared on the sample's input and target only. Two samples that share
  both but differ in metadata or sandbox files read as the same sample.
- **Redaction under a sample mismatch** uses the target from the first load. When attempts saw different
  samples, an error string in the JSON may be redacted against the wrong target.
- **A NUL byte in a checks-file path** ends in a traceback and exit 1, not exit 2.
- **Private sources:** the proof material, the ledger task and the eval room live in private repositories,
  kept unpublished so task solutions stay out of public data. `results/` headers name them as provenance.
- **Python API callers** must set `INSPECT_TRACE_FILE` themselves (only the CLI does), and set
  `scorer_check.run.KEEP_HF_TOKEN` to keep `HF_TOKEN`; only the CLI turns SIGTERM into an interrupt.
- `--repeat` is covered by the property test, not by a live flaky task.

## Before publication

Before publication, the frozen code (db56a8e, identical to the published code) went through these checks:
- a security scan;
- a secrets scan of the published history;
- a clean-clone install and test run;
- an economy review (a read of the code for anything that could be cut);
- a whole-tree blind review;
- checks of these documents against the code and `results/`.

The documents changed several times while those checks ran, so each check covers the commit it names, not
necessarily the published one. `verification/README.md` lists each check with that commit, its result and its
report. Two final runs at the published commit, a repeat of the secrets scan and a last documents check, are
recorded outside this repository. The checks found errors in the documents, which were corrected. They also
found one limit in the code, the first item under "Not covered", which is stated rather than fixed in v1.

## Review fixes

Each review fix was committed after a failing test. Review 1: the red suite run (81 failed) was at bda90fe,
and 136 passed at c9b032c. Review 2: the red run of the new tests (27 failed) was at 1a7b66c. Review 3: each
fix (r3-1 to r3-5, r3c-1 to r3c-3) follows its own red test commit; 182 passed at afe9524. Some new cases
already held before their fix (eleven review-1 type checks, two review-2 path forms, the scorer-exception
case); they are kept as guards.
