# 0014 Collection is parallel and one bad source never stops it

- Status: accepted
- Date: 2026-12-05
- Decided by: assistant

## Decision
- Feeds are fetched eight at a time using the standard library only, with
  conditional requests (ETag, Last-Modified) so unchanged feeds cost almost nothing.
- Feed parsing tolerates the usual mess: RSS 2.0, RSS 1.0, Atom, undeclared HTML
  entities, stray control characters, gzip.
- Every outcome is recorded per source (ok, unchanged, error, no feed) with a
  consecutive-failure counter that resets on success. `scripts/aoc status` warns
  about sources that keep failing.
- Items older than 14 days are not stored; future-dated items are distrusted;
  the same URL from two sources is stored once and remembered as seen by both.
- Sources with no feed are reported honestly, never scraped.

## Consequences
A whole collection run takes seconds, and a dead website is a line in a report, not a crash.
