Both rows ran on specter-lid. The history scan found no secrets, but the tree carries some internal residue you should decide on before publishing. The walkthrough installs and runs cleanly on 3.12 and 3.13, and the suite passes, but the README leaves three steps for a reader to guess. The scorer-check repo was not touched (`publish` is still 5c2ded9, working tree clean). Lid was rebooting when I started, so the first two connections failed, then ran fine. My first launch of the walkthrough had a bug in my own script (a shell variable used before it was set); I fixed it and reran only those stages. `[box scratch path, redacted]` on lid and the local bundle are deleted.

## Row ps: history scan

- **Tool:** gitleaks 8.21.2 (`[path, redacted]`). It scanned the full history (1 commit) and the working tree: no leaks found in either.
- **Commit:** 5c2ded9, the only commit in the bundle. Author and committer are both `jody <[email, redacted]>`, dated 2026-12-23T22:25:46-08:00. The message ends with `Co-Authored-By: Claude Opus 5.5 <[email, redacted]>`.
- **Email addresses in the tree:** none. The commit message has only the noreply address in that trailer.

Hits and dispositions:
- **Real name:** `LICENSE:3` reads "Copyright (c) 2026 Jody Edmondson". Intended, keep.
- **Internal wording, your call:** `PROOF_LIST.md:18` reads "[internal wording, removed before publication]". This is our internal process language in a public file. I'd suggest rewording it.
- **Internal IP, your call:** `results/freeze-3a92c5a-2422.txt:8` has "room's proxy ([private address, redacted])". It's a private [cloud provider redacted] address, so it isn't reachable from outside, but it does describe our network.
- **Internal references, your call:** the same file has "lid FINDINGS-2026-12-23" and "lid 86187c1". `results/*` also has many internal lid shas (feat/eval-room 86187c1, 8fa99db, 9ccb595, 03f9a93, 7d3cb1c, 95784f8). These are infrastructure provenance, not secrets.
- **Home paths, known infrastructure:** `/home/evalroom/...` appears in the headers of about 20 `results/*` files and in `results/container-tests.txt:3`. `PROOF_LIST.md:12` (`/home`, `/home/agent`) describes the upstream bug, so it's fine. The `~/.aws` mentions in `README.md:16` and `VERIFICATION.md:125` are documentation. No `/Users/` anywhere, and no "[user, redacted]" or "[user, redacted]" in the tree.
- **Token-shaped strings, all fake test fixtures:** `tests/test_review1.py:229,231,235` and `tests/test_review2.py:55,73,79` (values like `sk-test-not-a-real-key`, `hf_test_not_real`). Fine.
- **Infrastructure names, listed not flagged:** specter-lid (VERIFICATION.md:5,16 and every `results/*` header), "lid's eval room" (VERIFICATION.md:34,120 and `results/*`), rootless Podman, and `ghcr.io/patcheval-cve` images (a public upstream).
- **Binary files:** none.

## Row l: clean-clone walkthrough

Every run used a fresh clone from the bundle in an empty directory. Results were the same on 3.12.16 and 3.13.18.

| README step | Result |
|---|---|
| `uv sync` (with `--python 3.12` / `--python 3.13`) | ok |
| `uv run scorer-check checks.yaml`, as written | exit 2: `No such file or directory: 'checks.yaml'`. The repo ships no checks.yaml |
| Paste the README's minimal checks.yaml into the repo root, run again | exit 3. All four checks are `inconclusive ... error (environment): FileNotFoundError`, because `my_task.py` doesn't exist and the README never supplies one |
| Run section, bare `scorer-check checks.yaml` | exit 127, command not found. It needs `uv run` or an activated `.venv` |
| `scorer-check --help` (via `uv run`) | ok; the flags match the README |
| `--repeat 0` | exit 2 with a clear message, as the README says |
| "From Python": `from scorer_check import check_task, parse` | ok |
| pip path: `uv venv --seed` + `pip install .` | ok. pip ignores uv.lock (versions installed: inspect_ai 0.3.298, inspect-test-utils 1.14.1, inspect_scout 0.7.2) |
| pip path: `scorer-check --help`, then the minimal checks.yaml | `--help` ok; the minimal checks.yaml gives exit 3, same as above |
| My own step, not in the README: `scorer-check tests/tasks/checks.yaml` | Works on both versions and both install paths, exit 1 as designed. `sound_qa` and `sound_agentic` pass everything, including partial 0.5 and the three tampers "blocked". `substring_qa` fails idk and invalid (scored 1) as planted |

**Suite:**
- `uv run pytest` after a plain `uv sync`: collection error, `ModuleNotFoundError: hypothesis`, exit 2. pytest is installed (it comes in with inspect-test-utils), so the bare command looks like it should work.
- After `uv sync --extra dev`: **182 passed, 1 deselected, 0 skipped**, on both 3.12 (5m32s) and 3.13 (4m55s). The deselected test is the container test, removed by the default `-m 'not container'`.

**README errors and guesses a fresh reader hits:**
1. **No task file.** The Install section's `uv run scorer-check checks.yaml` can't work from a clone. The minimal checks.yaml points at a `my_task.py` the reader has to write, and doing it as written ends in exit 3 with a bare `FileNotFoundError` that doesn't name the missing file. Pointing to `tests/tasks/checks.yaml` as a working example would fix this.
2. **No test command.** Nothing says how to run the tests. The reader has to find the `dev` extra and run `uv sync --extra dev`, and the obvious `uv run pytest` fails on hypothesis.
3. **Bare command in the Run section.** It shows bare `scorer-check ...` without saying to use `uv run` or activate `.venv`.
4. **Missing task file exits 3, not 2.** A wrong `task` path reports as an environment error. That matches the README's definition of an environment error (the task would not load), but a reader of the path rules ("Anything else exits 2") could reasonably expect exit 2.
5. **No Quickstart section.** The README has only Install and Run.