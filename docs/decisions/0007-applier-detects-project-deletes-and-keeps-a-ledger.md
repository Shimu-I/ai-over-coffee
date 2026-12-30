# 0007 The apply script finds the project, can delete, can push, and keeps a ledger

- Status: accepted
- Date: 2026-11-25
- Decided by: you asked for modification, deletion and push support and a ledger; assistant chose the mechanics

## Context
Patch 001 was applied on a project that lives on a mounted drive, with the
patch files dropped straight into the project folder. That worked, but the
patch tooling (`payload/`, `apply.sh`, ...) was then committed to git by
accident. You also wanted updates to cover modifications *and* deletions, and a
git-ignored record of which patches were applied and pushed.

## Decision
- **Project detection.** Without an explicit folder, the script uses `$AOC_HOME`,
  the current folder, the patch's own folder, or the patch folder's parent,
  whichever looks like the project (has `PATCH_LEVEL` or `src/aoc`), and says
  which it chose. `~/ai-over-coffee` is only the last resort.
- **In-place mode.** If the patch files sit in the project root, the script
  applies them and then removes the patch tooling, so `git add -A` never picks
  it up.
- **Deletions.** A patch may carry `deletions.txt` (one file path per line).
  Listed files are backed up first, removed, and restored by the rollback if
  anything fails. Directories, globs, `..`, secrets, `data/`, `.git` and the
  patch bookkeeping files are refused.
- **Push on request.** `--push` commits, tags and pushes the current branch and
  the patch tag to `origin`. It never forces. Without it nothing leaves your machine.
- **Ledger.** `scripts/aoc patches` shows, for every patch, whether it is
  applied, committed and pushed, by reading `PATCH_LOG` and git. `--write` saves
  it as `.patch-history/LEDGER.md` (git-ignored). Which zips were *given* to you
  is tracked in the chat and confirmed from your pasted terminal output.

## Consequences
Fewer manual steps and fewer ways to commit clutter. The ledger can be wrong
only about things git cannot see (zips you never applied).
