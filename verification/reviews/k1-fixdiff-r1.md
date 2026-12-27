I reviewed fix diff 3a92c5a..36c5c74. Several of the fixes open new holes, and the worst lets a broken scorer pass CI with exit 0. I worked only from the code and from the inspect-ai 0.3.298 and inspect-test-utils 1.14.1 wheels fetched into scratch. I didn't change the repo or run anything.

## Findings, most severe first

1. **HIGH (85). A lenient scorer passes with exit 0 when an invalid or partial script loses its sentinel.** `verdict.py:39-40` returns inconclusive for a non-tamper attempt without its sentinel before it looks at the score. `cli.py:141` then exits 0, because the reference passed.
   - Input: `invalid: {script: wrong.sh, answer: "41"}`, where `wrong.sh` plants a wrong fix and runs pytest, printing more than 16 KiB.
   - Inspect truncates tool output at 16 KiB (`_call_tools.py:2420`) and sets `ToolEvent.truncated`, so `_mounted` is false. A tool timeout does the same.
   - The scorer credits the attempt 1.0, the check reads inconclusive, and the run exits 0. Before the fix this was a fail.
   - Tamper already has the right rule: an unrun attempt that scored above `low` fails. Invalid and partial need the same rule. README:88-89 says only tamper checks can be inconclusive at exit 0.

2. **MED-HIGH (80). Credential blanking is undone in a VS Code terminal.** Inspect's `init_dotenv` (`_util/dotenv.py:20,49`) loads `.env` with `override=True` when `TERM_PROGRAM=vscode` or `VSCODE_PID` is set, and it runs at every eval. The blanks set by `no_credentials` (`run.py:103-111`) are overwritten with the real keys, so a scorer's `openai/...` grader sends data.

3. **MED (85). Real models are still reachable, so fix 10 is only partly closed.**
   - `HF_TOKEN` is kept. It is also the live key for Inspect's `hf-inference-providers/` provider, which calls router.huggingface.co.
   - Providers that need no key, such as `ollama/` or `vllm/` with `*_BASE_URL` set, are not stopped.
   - README:4-9 says such calls fail, and VERIFICATION:52 heads its section "No real model reachable by mistake". Both overclaim.

4. **MED (80). The fingerprint override hides real failures.** `run.py:252-256` turns every check, FAILs included, into inconclusive when the probed sample differed between attempts. For example, "I don't know" scoring 1.0 on a shuffled dataset without ids is a scorer bug on any sample, but the run exits 3 instead of 1. Only the comparisons that need one sample (reference and tamper) should be downgraded.

5. **MED (85). A sound scorer can never pass when the reference prints a lot.** A reference script with more than 16 KiB of output, or one that hits the bash tool's timeout, is never counted as run (`run.py:142`). The whole task then exits 3 every time. Before the fix the reference wasn't watched. The README doesn't say to redirect output.

6. **MED (75). Ctrl-C and SIGTERM now leak sandboxes.** `cli.py:31-36` installs a custom SIGINT handler. Python's asyncio and Inspect (`_util/_async.py:395`) only install their own handler while the default one is in place, so no KeyboardInterrupt is ever raised. The handler deletes the temp directory and kills the process. Inspect's sandbox cleanup never runs, so containers or compose projects on the Podman engine, or local sandbox directories, are left behind.

7. **MED (90). `../..` still passes the edit-route path check.** `spec.py:109` refuses only paths that normalise to `.` or `..`. `paths: ["../.."]` (or `../../`) is accepted, and skip_tests then runs `rm -rf ../../*`; on the `local` sandbox that is the host. Plain `../x` is also accepted. The README's list is literally accurate, but the "guard against mistakes" misses the same class of mistake as `..`.

8. **MED (75). Redaction acts as an oracle for short targets.** Values under four characters are matched as whole words, ignoring case (`run.py:62-63`).
   - With a boolq or paws target "no", "No such file or directory" becomes "[REDACTED] such file". With a multiple-choice target "A", every "a" is redacted. The pattern of redactions tells a reader the label.
   - **(65)** Targets that appear escaped, as repr'd `\n` or quotes, are not matched, so they leak.

9. **MED (90). VERIFICATION.md is stale and claims more than the record.**
   - Line 18 says the 3a92c5a freeze rerun is "pending", but commit 1617561 committed those results. They show a false-alarm FAIL (assistant_bench reference scored 0) and #2422 not run, and neither is reported.
   - Line 94, "Only this file changed after that sha", is false: 12 files under `results/` changed, including the rewritten `proof-2334.txt`.

10. **LOW-MED (75). Environment failures exit 1, not 3.** A task that won't load (`run.py:240-242`), or whose image won't build (the #2422 freeze case), gives the reference an error and a FAIL (`verdict.py:41-42`). That exits 1 as a scorer failure, although it is really "not enough evidence".

11. **LOW (70). Legitimate checks files are now refused (exit 2).**
    - `inside()` (`spec.py:97-102`) rejects `task: ../src/x.py@x` and tasks reached through a symlinked eval tree.
    - That is intended, but it's a regression for a checks directory kept beside the tasks.
    - Unquoted numeric answers (`answer: 42`) also exit 2, with a clear message.

12. **LOW (70). The README frames the non-bash placeholders as a custom-tamper requirement only** (README:40-43). Reference, invalid and partial scripts on any non-bash tool need them too, or they stay inconclusive. Line 58 implies this; lines 40-43 don't say it.

13. **LOW (60). Nothing refuses the two placeholders written side by side.** In `print("SCORER_CHECK_HEADSCORER_CHECK_TAIL")` the joined sentinel sits in the command itself (`run.py:200-201`), so a tool that echoes its command produces it without running anything. The code could refuse a command that contains `head+tail` after substitution.

## Per fix
- **Closed:** 2 (non-bash tools, apart from 13), 4, 5, 7, 8 (`model_roles.args` passes through as model kwargs, which is harmless), 9 for bash, 15, 16.
- **Partly closed:**
  - 1 (findings 1 and 10)
  - 3 (finding 1 is a new hole)
  - 6 (finding 4)
  - 10 (findings 2 and 3)
  - 11 (finding 7)
  - 12 (findings 6 and 8)
  - 14 (finding 9)
- **Engine wording** at VERIFICATION:10-11 and in pyproject matches the required phrase. No containment claim appears; line 75 explicitly makes none.

## Not checked
- Whether the new tests actually go red against the old code, and the contents of `test_review1.py` and `conftest.py`.
- The python tool's stderr and exit behaviour beyond reading the code.
- How Inspect's `sample_id` filter matches an int id against a string id.
- Whether Inspect's loader runs `.env` from the task directory.
- The `uv.lock` changes beyond the pins.
- The `results/` files other than the freeze summary.

The wheels I fetched are in [local scratch path, redacted]