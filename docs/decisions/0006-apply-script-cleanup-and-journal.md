# 0006 The apply script cleans up and keeps a local journal

- Status: accepted
- Date: 2026-11-24
- Decided by: you

## Context
You wanted the zip deleted once it is applied, and a record of which patch was
applied each time the script runs, kept out of git.

## Decision
- After a successful apply, the script deletes `aoc-patch-NNN.zip` and the
  extracted `aoc-patch-NNN/` folder. It never deletes on failure, and keeps the
  folder if your terminal is standing inside it. `--keep-zip` opts out.
- Every run (applied, skipped, refused, failed) appends a row to
  `.patch-history/README.md`, a git-ignored journal.
- `PATCH_LEVEL` (needed to enforce order) and `PATCH_LOG` (one line per patch)
  stay committed, so a fresh clone still knows where it stands.

## Consequences
Your downloads stay clean and the local journal shows exactly what happened
on this machine, including mistakes.
