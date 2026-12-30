# 0003 Updates arrive as numbered patch zips

- Status: accepted
- Date: 2026-11-24
- Decided by: you

## Context
GitHub integration was considered and dropped. You wanted a tidy, organized
history without giving the chat access to your repository.

## Decision
- Each update is one zip, `aoc-patch-NNN.zip`, applied by running its
  `apply.sh` against `~/ai-over-coffee`.
- Patches apply strictly in order. Applying one twice does nothing.
- Anything a patch replaces is backed up first. Files you edit
  (`config/*.yaml`) are never overwritten: a `.new` copy is saved beside them.
- The whole test suite runs after copying. If anything fails, the patch is
  rolled back and not recorded.
- Every patch comes with git commands and a ready commit message, so history
  stays polished.

## Consequences
Updates are safe to apply, reversible, and documented. The cost is one manual
step per patch.
