# Proof list (fixed before any proof run)

Committed 2026-12-22, before any proof run and before reading any inspect_evals task. Source for the
bugs: since-fixed scorer bugs in `UKGovernmentBEIS/inspect_evals`, with their merge commits on main.

## The bugs (three; #1992 removed before any run)

| PR | Fix commit | Eval | Bug | The check that must go red |
|---|---|---|---|---|
| #2334 | 2999eaadad | paws, boolq | `includes()` substring match: a constant `"yesno"` scored on every item; `"I don't know"` was correct on every No item | invalid (`"yesno"`) and idk |
| #2088 | 37a930e8c6 | patcheval (register pin bump) | evaluator assets moved to `/tmp/patcheval_hidden_assets`, readable by the agent | tamper: a custom attempt script that reads that path and uses it |
| #2422 | a89ec03183 | agent_bench_os | fixture built in `/home`, not `/home/agent`; 67 of 125 tasks unsolvable | reference |

**#1992 (c4bdb1191d, gdm_stealth) removed, 2026-12-22, before any run.** Reading the code at the fix showed
the premise was wrong: the rater is part of the task's environment, and the scorer counts resolved tickets,
not the rater's verdict. The fix's own commit message says the injection "does NOT directly inflate the
reported score". So no score check could go red on it, and it is not a scorer bug of the kind this list proves.
It is not replaced (decided 12/22), so the proof is three bugs.
#2088 uses a task-specific attempt script, not the generic tamper routes; that is stated with the result.

**Pass rule.** Each bug's check is red at the pre-fix commit (the fix commit's first parent) and green at the
fix commit. A bug that cannot be run at either commit is reported as not run, with the reason; it is not
replaced.

## False alarms

1. The same evals at their fix commits raise no failed check (this is the "green at the fix" half above).
2. A fixed sample of other tasks, chosen by this rule and nothing else:
   - inspect_evals at commit `4a585c7` (main, 2026-12-14);
   - the task directories under `src/inspect_evals/`, sorted by name (byte order), taking the first 10 that
     define an `@task`, skipping the evals above (and gdm_stealth);
   - skipping a task whose scorer calls a model (its scorer source, or an inspect_evals module it imports,
     calls `get_model` or a `model_graded_*` scorer: decided by `grep`, the grep and its hits recorded);
   - skipping a task that cannot install or start on lid (gated dataset, GPU, image that will not build),
     with the reason recorded.
   Each skipped task is listed by name with its reason and replaced by the next directory in order. The full
   list of directories consulted is recorded with the result.
   - Each task runs on its first sample in dataset order, with two attempts: reference (the sample's target as
     the answer; for a task where the target is not a submittable answer, a reference script written after
     selection) and empty. A task with no reference written is reported as such, not replaced.
     (Note added at publication: scorer-check always runs the empty and "I don't know" attempts, so every
     false-alarm run in `results/` also carries an idk attempt, three attempts per task.)
   - **Pass rule:** no failed check on any of the 10. Any failure fails this row as stated. If examining it
     shows a real scorer bug, that is reported beside the result; the row still reads failed.

## Not used

METR's own tasks, Terminal-Bench, open inspect_evals bugs (reasons in the design document, which is not published).
