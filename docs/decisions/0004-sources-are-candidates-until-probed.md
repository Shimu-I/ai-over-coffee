# 0004 Sources are candidates until probed

- Status: accepted
- Date: 2026-11-24
- Decided by: assistant, accepted by you

## Context
Some labs have no official RSS feed, and feed URLs change. Guessing and
scraping blindly is fragile and may break a site's rules.

## Decision
- Feed URLs in `config/sources.yaml` are candidates, not facts.
- `scripts/probe_sources.py` checks each one from your machine: robots.txt,
  reachability, valid RSS/Atom, freshness, and homepage feed discovery.
- It reads robots.txt but cannot read terms of service. Reviewing those before
  relying on a non-RSS source is on us.
- No article-page scraping.

## Consequences
We learn what really works before depending on it. Sources without a feed are
reported honestly instead of papered over.
