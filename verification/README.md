# Checks before publication

Every check below ran before this repository was published. The first four rows reviewed code from before the
freeze. From the freeze (db56a8e) on, the code was identical to the published code. The documents changed while
the checks ran, so each check covers the commit it names. Reviews were done by fresh agents with no stake in the
code. Their reports are kept as written, except for redactions, each marked in place with "[... redacted]":
- local file paths, box scratch paths and the local username;
- email addresses;
- one private network address;
- internal wording.

Shas other than the published commits are from the private development history. The reports use the
project's labels for the checks:
- "row ps" is the secrets scan of the history;
- "row l" is the clean-clone install;
- "row n" is the economy review;
- "row j" is the check of the documents.

The file names also use "f" for a whole-tree review and "k" for a review of the code or of a fix.

Where a report says "your call" or "as you asked", it is addressing the person who asked for the check.

| Check | Commit | Result | Report |
|---|---|---|---|
| Blind review of the code (round 1) | 3a92c5a | 16 findings, each fixed after a failing test | `reviews/k0-review-3a92c5a.md` |
| Review of the round-1 fix diff | 3a92c5a..36c5c74 | new findings, fixed in round 2 | `reviews/k1-fixdiff-r1.md` |
| Review of the round-2 fix diff | 36c5c74..b7c0baf | 1 HIGH: the feature was cut, not patched again (any sample mismatch now exits 3); MEDs fixed (one fix later reverted, next row) | `reviews/k2-fixdiff-r2.md` |
| Review of the round-3 fix diff | b7c0baf..8144d5e | 1 MED: the feature was cut (ASCII tail filter reverted); LOWs fixed except one (a chained exception shows the cause's class), which stays | `reviews/k3-fixdiff-r3.md` |
| Freeze rerun (suite, proof, false alarms, ledger) | db56a8e | as expected; see VERIFICATION.md | `../results/freeze-db56a8e-*` |
| Whole-tree blind review | db56a8e | 2 HIGH, 4 MED, 6 LOW; resolved in the documents, as corrected text or as limits stated under "Not covered" | `reviews/f-whole-tree-db56a8e.md` |
| Reviews of the documents' fixes | cc42fd0, d4ad1dc, 301cbb5 | fixed in the documents | `reviews/docs-review.md`, `reviews/docs-review-last.md` |
| Economy review | 5c2ded9 (code identical to db56a8e) | about 1.6% of `src/` could be trimmed; recorded, not applied | `reviews/n-economy.md` |
| Secrets scan of the history, and clean-clone install (Python 3.12 and 3.13, uv and pip) | 5c2ded9 | no leaks; 182 passed, 1 deselected; README fixes | `reviews/ps-l.md` |
| Security scan (Claude Security 0.12.0, whole repository, high effort) | 97bde9c | no findings, stamped verified | `security-97bde9c/` |
| Check of the documents against the code, `results/`, and a fresh run of the README's commands | 97bde9c | 2 errors in the documents, fixed | `reviews/j-docs-97bde9c.md` |
| Reviews of those fixes | 82e7022, 6a9de40 | wording fixed | `reviews/docs-review-82e7022.md`, `reviews/docs-review-6a9de40.md` |
| Whole-tree blind review of the published code | 79b7153 | 1 HIGH (a failed reference, invalid or partial script still counts as run) and smaller items | `reviews/f-whole-tree-79b7153.md` |

## What happened to the 79b7153 review's findings

- **The HIGH** is stated as a limit in the README's Rules section and at the top of VERIFICATION.md's "Not
  covered". The project's stop rule kept the fix out of v1. Holding every script to exit 0 is planned for v2.

  The stop rule applies from the review of the round-2 fixes on (round-1 findings, a HIGH included, were
  patched in round 2). From that point, a serious finding in a feature leads to the feature being cut or its
  claim narrowed, not to another round of patches. That covers a HIGH, or a MED that could hide a false exit 0,
  as with the round-3 ASCII filter.
- **Item 2** (exit 0 with inconclusive checks) was already stated in the README's exit-code section.
- **Items 3 to 5** (fingerprint, redaction under a sample mismatch, NUL byte) are narrowed in "Not covered".
- **Item 6** (the empty attempt may submit "done") is contradicted by the suite: a planted scorer that errors
  on empty output goes red on the empty attempt (VERIFICATION.md, "What the suite shows").
- **Item 7's hygiene points:**
  - "other desk's run" was reworded in `results/` (the first published commit still holds the old phrase);
  - the private repository names are kept as provenance and disclosed under "Private sources";
  - terms like "economy review" and "stop rule" are now explained.

The secrets scan was repeated on the published history, and the documents were checked once more at the
published commit. Those two runs are recorded outside this repository.
