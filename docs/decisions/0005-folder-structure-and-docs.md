# 0005 Folder structure and docs convention

- Status: accepted
- Date: 2026-11-24
- Decided by: you asked for a fixed structure and a serial docs folder

## Context
You asked for a folder structure we follow, and a `docs` folder that keeps all
documents in serial order along with every decision.

## Decision
- The layout and its rules are in [STRUCTURE.md](../STRUCTURE.md).
- `docs/decisions/` holds numbered decision records. `docs/patches/` holds one
  numbered note per patch. `docs/README.md` indexes both.
- A test fails if numbering has gaps or the index is missing an entry.

## Consequences
The project explains itself. Adding a decision or patch means adding a file
and an index line, and the tests tell you if you forgot.
