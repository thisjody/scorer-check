# Claude Security results

This is a codebase scan of the whole repository scorer-check, at commit `97bde9c6249fd37ff39f333e0994c83f060f9e27`, run on 2026-12-27 (UTC) at `high` effort with no scope narrowing. It found **no vulnerabilities**: 0 critical, 0 high, 0 medium and 0 low.

## Coverage

The target held 59 tracked files. The inventory was asked for components of about 25 files each (about 3 components, with at most 48 kept), and it split the tree into two components:

- **scorer-check-src** (`src`): the CLI and library.
- **scorer-check-tests** (`tests`): the suite, its toy tasks and its attempt scripts.

One area was deliberately not examined:

- `results`. The inventory's reason: "Captured text output from past test and freeze runs; data only, no executable code."

The whole tree is accounted for. Each of the three top-level directories (`results`, `src`, `tests`) was either scanned or explicitly skipped.

Each component was read by two researchers per vulnerability category: injection and input handling, authentication and authorization, and cryptography and secrets. One more researcher read the files outside the components, for every kind of vulnerability, and one read the boundaries between the components. That is 14 researchers dispatched, and all 14 returned. Neither component's researchers were asked about memory-safety bugs (`scorer-check-src:memory-and-unsafe`, `scorer-check-tests:memory-and-unsafe`). The workflow made that decision from the language alone, before the researchers were briefed, because it took the code to be all in a managed language.

What the researchers report not having read, in their own account:

- **scorer-check-src:**
  - `tests` and `results` were outside the component.
  - A `CLAUDE-SECURITY-*` artifact directory is not repository code.
  - Inspect's installed sources were not present locally, so one researcher could not check whether Inspect also loads a `.env` from the task file's directory. They noted that task code is documented as trusted and already runs on the host.
- **scorer-check-tests:** `src/scorer_check/verdict.py` and `src/scorer_check/__init__.py` were read only as background, since they are outside the component.

No candidate findings reached the panel, so there was one verification run and no candidates were lost or left unverified.

## Findings

None.

## What was verified

The researchers read the code and proposed no candidate vulnerabilities, so the three-lens verification panel (reachability, impact, defences) had nothing to vote on. Nothing in this scan executed the repository's code: no tests were run and no exploits were attempted. The result comes from reading the code. The verification status is the one stamped in the revision file beside this report.
