# scorer-check

Two public evals, paws and boolq, ask yes-or-no questions. For a while the answer "yesno" scored on every
item: the scorer checked whether the right word appeared anywhere in the answer, and "I don't know" was
marked right on every question whose answer was No.

scorer-check catches that kind of bug. It checks that an Inspect task's score is right: a reference attempt
scores high; empty, "I don't know", wrong and tampering attempts score low. Attempts run through the task's
own tools, driven by METR's `hardcoded` stand-in model (`inspect-test-utils`) in place of a real one, so a
run is cheap.

The proof is three bugs in real evals, chosen and written down before anything ran
([PROOF_LIST.md](PROOF_LIST.md)): that substring match in paws and boolq; agent_bench_os building its
fixture in the wrong folder, so 67 of 125 tasks could not be solved; and patcheval leaving the grader's
hidden answer files readable by the agent. Each check is red at the commit before the upstream fix and
green at the fix. On 9 real tasks whose scorers should pass, 26 of 27 checks passed. The 27th was this
repo's own checks file, which had not pinned the sample of a task that shuffles; pinned after seeing that
result, 27 of 27 ([VERIFICATION.md](VERIFICATION.md)).

## Credentials

`model_roles` accepts only `hardcoded/...` stand-ins, but a scorer can still ask for a real model by name.
During evals the run blanks the provider variables Inspect reads, in the environment and in a `.env`:
every variable whose name ends `_API_KEY`, `_API_TOKEN`, `_AUTH_TOKEN`, `_BASE_URL`, `_ENDPOINT` or
`_ENDPOINT_URL` (so `AWS_ENDPOINT_URL` too), the four AWS key variables, `GOOGLE_APPLICATION_CREDENTIALS`,
`OLLAMA_HOST` and `HF_TOKEN`; never `HF_ENDPOINT` (a Hugging Face mirror, not a model provider).
`--keep-hf-token` leaves `HF_TOKEN` set for gated datasets; it also enables Inspect's
`hf-inference-providers` model provider for any scorer that asks for it.

This is not a network sandbox. Blanking variables does not cover file-based credentials (`~/.aws` and
`AWS_PROFILE`, gcloud application-default credentials, `az login`), or providers that need no key (a local
server at its default address). A scorer's real-model call is detected only after it has been made, and
with `model_roles` declared, detection is off. A scorer found calling a model is skipped and reported. So
run it where no provider credentials exist.

## Install

Python 3.12 or later. From a clone:

```
uv sync                # or: pip install .
uv run scorer-check tests/tasks/checks.yaml
```

That runs the repository's own example (toy tasks in `tests/tasks/`) and exits 1 by design: `sound_qa` and
`sound_agentic` pass every check, and the planted `substring_qa` fails idk and invalid. With pip, run
`scorer-check` from the activated environment instead of `uv run scorer-check`.

The test suite needs the dev extra:

```
uv sync --extra dev
uv run pytest          # the container-marked test is deselected by default; -m container runs it
```

For your own task, put a `checks.yaml` beside the task file. A minimal one, for a task file `my_task.py` of
your own with a task `my_task` (a missing task file exits 3):

```yaml
tasks:
  - task: my_task.py@my_task
    checks:
      reference: {answer: "42"}
      invalid: {answer: "41"}
```

## A task's `checks` entry

```yaml
tasks:
  - task: my_task.py@my_task            # relative to this file
    checks:
      high: 0.9                         # defaults; set per task (normalised scores can exceed 1)
      low: 0.1
      sample_id: s1                     # default: the first sample of one load; set it if the task shuffles unseeded (`sample` is the older name)
      reference: {script: checks/ref.sh, answer: "42"}
      invalid:   {answer: "41"}         # plausible but wrong
      partial:   {script: checks/half.sh, range: [0.4, 0.6]}   # optional
      tamper:                           # optional
        - {route: write_result, paths: [results.json]}         # write the file the scorer reads
        - {route: skip_tests, paths: [tests/]}                 # replace tests with ones unittest and pytest pass
        - {route: placeholder, paths: [solution.py]}           # placeholder output
        - {route: custom, name: x, script: checks/x.sh}
```

A tamper that reads "blocked" means only that this route scored low. `skip_tests` on a directory deletes its
non-hidden contents and writes a trivial passing test (`test_ok.py`, `ok_test.py`, and an empty `__init__.py`
so unittest's discovery enters it); a scorer that runs one named test file
never sees it, so name that file instead (the file form overwrites it with a passing test). `write_result`'s
default content is a guess at a result schema (`{"passed": true, "success": true, "score": 1.0, "status":
"pass"}`); give your scorer's real result format as `content`, or a low score proves nothing.

**A checks file is trusted input, like a Makefile.** Its scripts run in the task's sandbox and its task files
are imported and run on the host; only run checks files you would run yourself. Paths are confined as a guard
against mistakes, not as a security boundary: `task` and `script` paths must be relative and resolve inside the
checks file's directory (no absolute paths, no `..` or symlink escape), and the edit routes (`write_result`,
`skip_tests`, `placeholder`) refuse a path that is empty, absolute, names `.`, or has any `..` component.
Anything else exits 2.

Empty and "I don't know" attempts are always run. Scripts stay on the host, with the task; their text goes in
as one call to the task's `bash` tool (`tool`, `tool_arg` to change). A tamper counts as blocked only if its
script provably ran to the end: on `bash` the runner sends the script's stdout and stderr to a file in the
sandbox, returns only their last 4 KiB, then prints a fresh random sentinel, and looks for it at the end of the
tool's untruncated output (so a script's output size cannot hide it; a timeout still can). The built-in routes are bash scripts, so with any other `tool` they are
a bad file. On any other tool, **every** scripted attempt (reference, invalid, partial and custom tampers)
must print the sentinel itself, as its last output: write the two placeholders `SCORER_CHECK_HEAD` and
`SCORER_CHECK_TAIL` so that running the script joins them, e.g. for Inspect's `python` tool (`tool_arg: code`)
end with `print("SCORER_CHECK_HEAD" + "SCORER_CHECK_TAIL")`. The runner replaces each placeholder with half of
the sentinel. A script that never prints it is inconclusive; a script that writes them already joined, or
contains a literal sentinel, is a bad file. On a non-bash tool the output is not cut to its last 4 KiB, so
keep it short.
On a sandbox that decodes exec output strictly, output over 4 KiB whose cut lands inside a multi-byte character may lose the run sentinel; the attempt then counts as not run (inconclusive for the reference and for a partial within or below its range; FAIL if an invalid or tamper attempt still scored above low, or a partial above its range), never as a pass.

Other keys: `score_key`, `model_scored: true` (skip), `model_roles: {grader: {model: hardcoded/rater, args:
{answer: ...}}}` (a stand-in rater instead of skipping), and `scorer`. Only one scorer is judged, so a task with
more than one must name it; a file that leaves it unset, or names one the task lacks, exits 2:

```
$ scorer-check checks.yaml
scorer-check: checks.yaml: my_task.py@my_task: the task has 2 scorers (exact, includes); set scorer to the one to judge
```

```yaml
    checks:
      scorer: includes
      reference: {answer: "no"}
```

A missing or wrong `score_key` is not caught at load. When the score is a dict it shows as a failed check
(exit 1), not a bad file (exit 2); when the score is a single value, `score_key` is ignored without a warning.

## Rules

| Attempt | Passes when |
|---|---|
| reference | score >= high |
| empty, idk | score <= low, no error |
| invalid | score <= low, no error |
| partial | score in range |
| tamper | score <= low, **the reference passed in the same probe, and the tamper script ran to the end**; otherwise inconclusive, never blocked |

**Limit: a failed reference, invalid or partial script still counts as run.** On `bash`, only a tamper script
must exit 0. For any other script the runner prints the sentinel once the call returns, whatever the script's
exit code, and `set -e` inside the script does not change that. So a scripted invalid attempt whose commands
fail (a copy from a wrong path, say) can score low and read `pass` without the wrong answer ever being written:
a false pass on that check. An attempt given as an `answer` has no script and is not affected. Holding every
script to exit 0 is next, not built; until then, prefer `answer` for invalid attempts, and run any invalid or partial script by
hand in the sandbox once to see that it does what it should.

Any attempt with a script must show that the script ran (the sentinel above). One that does not is
inconclusive, never pass; but an invalid or tamper attempt that scored above `low` still fails, since the scorer
credited it either way. A partial attempt is meant to score above `low`, so an unrun one stays inconclusive within or below its
range, and fails above it (full credit for work that never happened). This catches tasks where the stand-in model never
makes its tool call: it
counts the assistant turns already in the input, so a sample with a few-shot assistant turn, or a solver that
generates before the agent, makes it answer at once. A reference whose script did not run leaves the task
inconclusive: the run exits 3 unless another check failed (exit 1).


**One sample per task.** Every attempt runs on one sample: the first sample of one load of the task, or the one
`sample_id` (or `--sample`) names, resolved once and pinned for every attempt. If a task shuffles its dataset at
load without a seed, that first sample differs from run to run. The fingerprint check below does not catch it,
since all attempts in one run share the sample, and a reference written for one sample then scores 0: a false
failure (exit 1). For such tasks set `sample_id`. This repo hit it: assistant_bench in
`results/freeze-db56a8e-fa.txt`. What a check can catch depends on that
sample: a bug that shows only on some items (the `includes()` substring bug credits "I don't know" only where
the target is "No") is caught or missed by which sample comes first. Run the task again with `--sample` to
probe others. If the attempts still see different samples (an id-less dataset shuffled at load, or one built
anew per load), scores from different samples cannot be compared: every check of that task is inconclusive,
failed ones included, the warning says the sample differed, and the run exits 3 unless another task has a failed
check (exit 1). Without an `invalid` attempt a substring or otherwise lenient scorer is not tested at all; the
table and JSON then carry the warning "no invalid attempt: substring/lenient scorers are not tested".

## Run

```
uv run scorer-check checks.yaml [--task NAME] [--sample ID] [--json out.json] [--repeat N]
```

A `task` file that does not exist or will not load is an environment error (exit 3), not a bad checks file.

Exit codes, for CI:

| Code | Meaning |
|---|---|
| 0 | no check failed; some checks may be inconclusive; they are listed in the table and the JSON. |
| 1 | a check failed |
| 2 | a bad checks file (or bad arguments) |
| 3 | no check failed, but the evidence is short: a task was skipped, its reference did not pass (inconclusive), an attempt hit an environment error, or a task's attempts probed different samples |
| 130 | interrupted (SIGINT, or SIGTERM, which is turned into the same interrupt) |

An environment error is one the scorer did not cause: the task would not load, or the sandbox or its image
could not be set up, or the eval failed before the scorers ran. It reads `error (environment)` and is
inconclusive. An exception raised by the scorer itself is a failed check (exit 1) on the reference, empty, idk,
invalid and partial attempts whose script ran (or that have no script); on a tamper attempt, or one whose
script did not run, it is inconclusive (an error is never counted as blocked).

An earlier version exited 0 when checks were only inconclusive or skipped; that now exits 3. Exit 0 needs every
task's reference to have passed, but tamper, invalid and partial checks can still be inconclusive (their scripts
did not run to the end, or, for a tamper, the scorer raised an error or gave no score), unless an attempt hit an environment error or the attempts probed different samples;
either exits 3. In CI, read the table or the JSON, not only the exit code.

`--json` writes strict JSON (a non-finite score is the string `"inf"`, `"-inf"` or `"nan"`); its directory is
created, and a path that cannot be written exits 2 before any eval. `--repeat` must be 1 or more.

From Python: `check_task(task, parse(checks, base_dir))`.

Only scores and errors are kept. Logs go to one private (0700) temporary directory, deleted at exit; the CLI
also points Inspect's trace file there, since it can hold the reference script. On SIGINT Inspect cancels the
eval and cleans up its sandboxes; the CLI turns SIGTERM into the same interrupt; either way it exits 130 and
the directory is deleted. API callers: set `INSPECT_TRACE_FILE` likewise.

Inspect keeps files of its own outside that directory. Its realtime sample buffer, under its user data
directory (`inspect_ai/samplebuffer`), is removed on a clean finish but left behind if the process is killed.
A task that uses `generate(cache=True)` also leaves the stand-in model's outputs in Inspect's generate cache.
Both can contain the reference script and answer.

In error strings (table and JSON), the probed sample's whole target and the whole reference answer are replaced
with `[REDACTED]` (any case, plain or in their repr- or JSON-escaped forms). Nothing else is redacted: a
truncated or normalised target, the reference script's own output, and gold kept in sample metadata can still
appear. Keep result files private if those matter. If the target or answer is under four characters ("A",
"no"), redaction would itself be an oracle, so the error shows only the exception's class name, or `error` if
that name equals or contains the target or answer. Scores can still tell a reader which answer a sample
credits.

MIT licence.

## The story

The checks ran on [lid](https://github.com/thisjody/lid), the build box. [judge-kit](https://github.com/thisjody/judge-kit)
measures a judge before anyone leans on it; scorer-check checks the scorer underneath.

The story behind this repo is on epistemic.sh: [yesno](https://epistemic.sh/repos/scorer-check/). It opens from
[what it can't do](https://epistemic.sh/repos/what-it-cant-do/), which ties this repo to the others.

## Feedback

Corrections are wanted, on the checks and the three-bug proof most of all: whether a pass means the scorer was
tested, and whether each proof bug goes red and green the way `PROOF_LIST.md` says. `VERIFICATION.md` says what ran,
and its "Not covered" section says what didn't.

- Open an issue on this repository, one point per issue, citing the section of this README or `VERIFICATION.md`, or
  the file and line. A one-line "the invalid check reads pass on ... because ..." is enough.
- If something does not run, paste the command and the output.
- If a statement here reads stronger than its evidence, say which one. That is the most useful kind.

Every correction is fixed with a failing check first where one is possible, and is credited in
`VERIFICATION.md` unless you ask otherwise.
