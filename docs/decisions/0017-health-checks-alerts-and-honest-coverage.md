# 0017 Health checks, quiet alerts and an honest promise about coverage

- Status: accepted
- Date: 2026-12-14
- Decided by: you asked for a health check and visible failures; assistant chose the checks

## Decision
- `aoc health` reports **alerts** (needs you) and **notes** (worth a look). It checks: news collected
  recently, today's edition built and delivered, older editions never delivered, sources that keep
  failing, feeds that answer but are silent, sources with no feed, pauses in collection, database
  integrity, free disk space and whether the schedule is installed.
- `aoc health --notify` emails alerts only, and the same set of problems at most once every 24
  hours. If email is not set up, or the alert email fails, it tries again at the next run. When
  everything is healthy again the memory resets, so a new problem alerts at once.
- **Rolling backfill:** every collection re-reads each feed in full and de-duplicates, so after an
  outage everything still listed in a feed is picked up. A pause longer than 6 hours is reported as
  a coverage gap.
- **What we do not promise:** items that left a feed during a long outage cannot be recovered. This
  system makes gaps visible and recovers whatever is still available; it does not guarantee zero
  missed news.

## Consequences
You hear from it when something needs you, rarely, and never for the same problem twice in a day.
