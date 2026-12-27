The history and timeout sentences hold up. The "Before publication" section has three problems: two MED, one HIGH.

**VERIFICATION.md:170-171 (HIGH)**
- **Claim:** "...found errors in the documents, not in the code. Those were fixed, and the corrected text was reviewed against the code once more."
- **What's true:** the last docs-review commit is 97bde9c. Two more doc commits came after it, 82e7022 ("row-j fixes") and 6a9de40 (this diff, which adds this sentence and the new timeout wording). Nothing in the repo shows a review of either.
- **Severity:** the sentence says a check happened on text it never covered, its own wording included. It only becomes true if this review counts and finds nothing.

**VERIFICATION.md:163 (MED)**
- **Claim:** "These checks ran on the frozen code, which is this code, before publication."
- **What's true:** the code matches. `git diff --stat db56a8e publish` touches only README, VERIFICATION, PROOF_LIST and results/. But three of the five items cover more than code: the whole-repository security scan, the secrets scan and the documents check. Those ran on an earlier tree, because VERIFICATION.md changed afterwards in 82e7022 and 6a9de40.
- **Severity:** a reader will take "this code" to mean the published commit. Saying the checks ran on the code at db56a8e and the documents as of 97bde9c (or whatever sha was actually checked) would be accurate.

**VERIFICATION.md:165 (MED)**
- **Claim:** "a scan of the repository's history for secrets."
- **What's true:** the old text said "published history", which at the time was 5c2ded9 plus doc commits. That history no longer exists. The published history is now 79b7153, made afterwards, and nothing shows it was scanned. "The repository's history" can also be read as the private history, which still holds the unredacted private address (fixed only in 301cbb5).
- **Severity:** the new wording hides which history was scanned. The risk is small, since 79b7153 has the same tree as publish-pre and differs from the scanned state only in doc text. But as written the claim can't be checked and reads as if it covers the published commit.

**VERIFICATION.md:160-168 (LOW, possible understatement)**
- **Claim:** the five-item list of checks that ran before publication.
- **What's true:** 82e7022 applied "row-j fixes", from a check that isn't on the list and isn't named anywhere in VERIFICATION.md.
- **Severity:** I haven't checked what row j is. If it was a blind review, it is missing from the list.

**VERIFICATION.md:135-137 (LOW)**
- **Claim:** "A tool call that Inspect records with an error or as truncated is treated the same way on any tool."
- **What's true:** this matches the code. `run.py:194` `_mounted` requires `e.error is None and e.truncated is None` and has no tool-name exception. Two nuances:
  - the rule is applied per attempt: an errored call only counts as not run if no other call to that tool ended with the sentinel cleanly;
  - only the truncated half is tested (`tests/test_review1.py:217`); no test shows the error half.
- **Severity:** the text doesn't claim a test, so this is not wrong, just unbacked by tests.

**Checked and true:**
- **Lines 9-12:** the published branch is one commit, and the code is identical to db56a8e (only PROOF_LIST, README, VERIFICATION and results/ differ).
- **Lines 14-15:** 5a7137f changes only results/. Since then, only README, VERIFICATION, PROOF_LIST and the one address line in `results/freeze-3a92c5a-2422.txt` have changed, and the squash commit 5c2ded9 differs from d4ad1dc only in VERIFICATION.md.
- **Non-bash and not-run verdict rules:** they match `verdict.py:36-51` for tamper, invalid, partial and reference.
- **Dropping "A timeout does the same on any tool":** this rightly narrows an untested claim, and it is consistent with README.md:88 ("a timeout still can").

No internal contradictions found.