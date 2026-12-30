# 0010 Defaults live in code; config files only override

- Status: accepted
- Date: 2026-12-05
- Decided by: assistant

## Context
Patches never overwrite `config/config.yaml` because you may have edited it.
That means new settings added by later patches would never reach you.

## Decision
Every setting has a safe default inside `src/aoc/config.py`. Files only
override: `config.yaml`, then `config.local.yaml` (git-ignored). A missing or
shortened config file can never break the program, and a changed shipped
config arrives as `config.yaml.new` for you to compare.

## Consequences
Upgrading never requires editing your config, and deleting a setting is always safe.
