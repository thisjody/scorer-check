Blind review of `[local path, redacted]` at **3a92c5a**, read from git objects only. I modified nothing and ran no tests. The one thing I fetched was the `inspect-test-utils` 1.14.1 wheel from PyPI, unpacked into scratch so I could read `hardcoded.py`. Findings are ordered most severe first; everything below confidence 60 is dropped.

**1. CI reads "inconclusive" and "skipped" as green** (high, 90). `cli.py:62` exits 1 only when a check fails. If every tamper is inconclusive (not mounted, errored), or every task is skipped as model-scored, the exit is 0 with no evidence behind it. Several findings below lead to exactly that state.

**2. Non-bash `tool`: a tamper that never ran can read as "blocked"** (high, 75). `run.py:59,77-78`: the sentinel only applies to bash. For any other tool, "mounted" just means the tool call didn't raise. The built-in routes always produce bash (`spec.py:55-79`). With `tool: python, tool_arg: code`, the write_result route's `mkdir`/`printf` becomes a Python SyntaxError. Inspect's python tool returns that as output rather than an error, so the tamper counts as mounted, scores low, and is reported as blocked. README:39 ("ran to the end") claims more than this.

**3. Scripts only run when the sample input has no assistant messages** (medium-high, 75). `hardcoded.py` picks its next action by counting the assistant messages already in the input. A sample with few-shot assistant turns, or a solver that calls `generate` before the agent, skips the script and goes straight to submitting. Effects:
- a sound scorer fails the reference check (a false positive);
- invalid and partial attempts with scripts pass without their scripts running (a false negative);
- tampers come out inconclusive, so the run exits 0.

**4. A broken `includes()` scorer passes every check when no `invalid` attempt is given** (medium, 90). `spec.py:101-108`: `invalid` is optional, and the empty and idk answers are fixed strings. Take a substring scorer whose first sample's target is "yes": `""` and `"I don't know"` both score low and the reference passes, so everything is green. Two related points:
- Only one sample is probed, so detection depends on which sample comes first. proof-2334 shows boolq's "Yes" item passing at the buggy parent.
- A scorer can also recognise the probe and behave only then: the model name `hardcoded/scorer-check` is fixed, the model's message reads "Executing bash with args: …", and the IDK string is a constant. Severity is low-medium, since only a deliberately adversarial scorer would do this.

**5. With several scorers, only the first is judged, silently** (medium, 80). `run.py:31`: if `scorer` isn't set, the code takes the first scorer in the dict and gives no warning. With `scorer=[sound(), broken()]` and the broken one carrying the headline metric, every check passes.

**6. The default sample can differ between attempts** (medium, 65). `run.py:67`: each attempt is a separate `eval` with `limit=1`. If the task shuffles its dataset without a seed, the reference, invalid and tamper attempts each land on a different sample. The control rule's "reference passed in the same probe" then refers to another item. The fix is to resolve the first sample id once and pass it to every attempt.

**7. Field types are not validated, which leads to wrong verdicts and wrong exit codes** (medium; 90 for the crashes, 70 for the agent behaviour). `spec.py:86-93,110-113`, `cli.py:52`. Unquoted YAML (`answer: 41`, `answer: no`) produces an int or a bool. Concrete cases:
- **Non-string `answer`:** in a react task the submit call fails its schema check and the model retries until the message limit. The answer is never submitted and the attempt scores low, so `invalid` passes vacuously.
- **`model_scored: "false"`** (quoted) is truthy, so the task is skipped and the run exits 0.
- **Quoted thresholds `low: "0.1"`, `high: "0.9"`** pass the string comparison at parse time. They then raise a TypeError in `judge` after all the evals have run, which shows as a traceback and exit 1. CI reads that as a failed check, not a bad file.
- **`range: ["a","b"]`:** the uncaught ValueError also exits 1, not 2.
- **`low: .nan`:** any tamper score is reported "blocked", because `score > nan` is False. The task still fails overall, through the empty check.

**8. Typos inside an attempt are silently ignored** (medium, 85). `spec.py:62,78-79,93`: unknown keys inside reference, tamper and other attempt dicts are not rejected.
- `{route: placeholder, path: [solution.py]}` (`path` for `paths`) drops the file write, keeps the answer, still counts as mounted, and is reported "blocked".
- `reference: {script: r.sh, anwser: "42"}` silently submits "done".

**9. The sentinel string appears in the command itself** (medium, 65). `run.py:60,78`: `echo scorer-check:script-done` is part of the command text. If a task's `bash` tool echoes its command in its output (a terminal-style wrapper), the sentinel shows up even when the script failed, so it counts as mounted and can read as blocked. The reverse case: if output is large enough for Inspect to truncate, the sentinel can be cut off, and a sound scorer's tamper comes out inconclusive.

**10. A real model can be called before "model-scored" is detected** (medium, 80). `run.py:65,95`. If the scorer names a model explicitly, or the Task binds `model_roles` itself, the reference transcript (including the script) goes to a real provider whenever API keys are set. Only after that is the task skipped. `model_roles` in a checks file also accepts any provider, not just `hardcoded`. README:5 ("no model is called") claims too much, and VERIFICATION:56 presents this as a narrow edge case when it is the general one.

**11. Paths in a checks file are not confined, and checks files are code-equivalent** (medium, 90 for the mechanism). `cli.py:49-50`, `spec.py:75,86`.
- `task: /abs/evil.py@x`, or a path with `../`, loads arbitrary Python.
- `script: ../../x` reads any file on the host and sends its text into the sandbox and the transcript.
- skip_tests runs `rm -rf {q}/*`. Under the `local` sandbox (the only one the tests use) that runs on the host, so `paths: [/]` or `[..]` is destructive.
- No doc says a checks file must be trusted input.

YAML loading itself is `safe_load`; I found no way to execute code through the parser.

**12. Reference material can leak outside the deleted directories** (medium-low; 75 for SIGTERM, 65 for error strings).
- `cli.py:26-28`, `run.py:62`: on SIGTERM or SIGKILL (a CI timeout or cancel), neither the atexit hook nor the `TemporaryDirectory` cleanup runs. `/tmp/scorer-check-trace-*/trace.log` and `/tmp/scorer-check-*/` (the full .eval log, including the reference script) stay on the machine. On a self-hosted runner, later jobs can read them.
- `run.py:70,73,80`: the first 200 characters of scorer and sample error messages go verbatim into the table and the JSON, and so into anything committed to `results/`. A scorer raising `f"expected {target}"` would commit the gold answer.

**13. results/ discloses gold labels** (low, 70). `results/proof-2334.txt` names specific items with their answers: "boolq_fad7fa57 (first No)", "boolq_0cd70254 (first Yes)", paws sample 1 = No and sample 3 = Yes. That is the solution for those items. I found no canary strings or solution scripts anywhere in the 16-commit history.

**14. The docs disagree with the code and the results** (medium, 85-90).
- **Contradicted by results/:** VERIFICATION.md:50-53 still says the container test is not run, that "only the local sandbox has run", and that the proof is "not run. No inspect_evals material was fetched or read." `results/` shows all of these ran.
- **Wrong engine wording:** VERIFICATION.md:63 says "stock Inspect + Docker", which breaks the claim language. The repo never states the Podman claim positively.
- **Results came from an older commit:** every proof, false-alarm and container result ran at 6825826. `spec.py` changed afterwards (the skip_tests fix). The container test exercised skip_tests at the old code; this is only partly disclosed.
- **"Tested" line is inaccurate:** VERIFICATION:68-69 says the tested code is "the commit that adds this line". That commit (6c404e0) also edited `toy.py` and `test_planted.py` after the 14c7e1e run. The edits are docstrings only.
- **Thin false-alarm evidence:** the false-alarm run covered only reference, empty and idk. There is no third-party false-alarm evidence for the invalid, partial or tamper routes.
- **Stale plan shipped:** `VERIFICATION_PLAN.md` ships with every row NOT_RUN and internal internal process text in it.

**15. JSON and exit-code edge cases** (low-medium, 85).
- `run.py:39-41`, `cli.py:61`: an infinite score, or `high: .inf`, is serialised as `Infinity`, which strict parsers such as `jq` reject.
- `--json` is written only after every eval finishes. If its parent directory doesn't exist, the result is a traceback and exit 1.
- `--repeat 0` or a negative value is not validated. If the eval raises, the outcomes list is empty and `combine([])` throws IndexError at `verdict.py:60` (confidence 60).

**16. Dependencies** (medium-low, 80).
- **Loose `inspect-ai` range:** `inspect-ai>=0.3.298,<0.4` is a range, not a pin. The code depends on the `"scorers"` span name and the shape of `ToolEvent.result`, and `hardcoded.py` imports private `inspect_ai._util` / `inspect_ai.log._samples`. A later 0.3.x release could silently switch off model-scored detection or the mount proof.
- **Unbounded:** `pyyaml>=6` and `hatchling`.
- **Very new locked versions** (all under two weeks old at review): pyyaml 6.0.5 (2026-12-15), inspect-ai 0.3.298 (12-16), inspect-test-utils 1.14.1 (12-15), inspect-scout 0.7.2 (12-16).
- **Extra runtime dependencies:** inspect-test-utils pulls in pytest and inspect-scout at runtime.

**Not checked**
- Inspect 0.3.298's own source, so these behaviours are inferred, not verified:
  - bash/python tools returning output rather than raising on failure;
  - output truncation keeping the head;
  - the `"scorers"` span name;
  - how submit handles a schema mismatch;
  - how the sample buffer is cleaned up.
- No test or eval was run. The property test I only read.
- The raw logs on the box, Hawk, real container behaviour, and the actual scripts used for the #2088 and apps proofs (they're off-repo).
- The full `uv.lock` hash audit, and the LICENSE body.
- inspect-test-utils beyond `hardcoded.py`.