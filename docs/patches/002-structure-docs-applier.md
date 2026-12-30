# Patch 002 - Folder rules, docs folder and a smarter apply script

- Date: 2026-11-25
- Requires: 001

## What changed
- Added `docs/` with the folder rules, eight decision records, patch notes and a roadmap.
- Added a test that keeps docs numbering consecutive and indexed.
- The apply script now:
  - finds the project folder by itself and says which one it chose (decision 0007);
  - works when patch files were dropped into the project root, then tidies them away;
  - supports deleting files (`deletions.txt`), with backup and rollback;
  - deletes the applied zip and keeps a git-ignored journal (decision 0006);
  - offers `--push` to commit, tag and push (never forces).
- Added `scripts/aoc patches [--write]`: a ledger of applied / committed / pushed
  per patch, saved to the git-ignored `.patch-history/LEDGER.md`.
- Added `.github/workflows/tests.yml` so GitHub runs the tests on every push (decision 0008).
- Root `README.md` points at the docs.

## How it was tested
Docs consistency test and ledger tests (with a real throwaway git repo and a
local bare remote), plus apply, re-apply, cleanup, deletion, rollback, ordering,
in-place, auto-detection and push runs on throwaway folders.
Not tested: pushing to real GitHub (needs your login) and the workflow itself
(it runs on GitHub after your first push).

## Commit message
`docs: folder rules, numbered docs, ledger and smarter apply script (patch 002)`
