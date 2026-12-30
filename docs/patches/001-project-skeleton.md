# Patch 001 - Project skeleton, config, SQLite schema and source probe

- Date: 2026-11-24
- Requires: nothing

## What changed
- Project layout, `config/config.yaml`, `config/sources.yaml` (candidate feeds).
- Versioned SQLite schema (sources, articles, clusters, collection_runs,
  editions, delivery_log) and the `aoc init-db` / `aoc status` commands.
- `scripts/probe_sources.py`, a robots.txt-aware feed probe.

## How it was tested
16 unit tests (config, database, probe against local fake servers), plus
apply, re-apply, rollback and ordering checks on throwaway folders.
Not tested: real websites (the probe needs your network).

## Commit message
`feat: project skeleton, config, SQLite schema and source probe (patch 001)`
