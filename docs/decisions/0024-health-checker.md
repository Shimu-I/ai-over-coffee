# 0024 A health checker that watches the daily paper

- Status: accepted (extends 0019 and 0021)
- Date: 2026-12-31

## Context
The daily run emails its own errors, but a run that never starts cannot report anything. The reader wants to see at a
glance that today's paper was sent.

## Decision
- `scripts/watch.py` checks five things: today's paper, the daily job, the 6:00 start, the notebook's storage and its page.
- It is a separate GitHub job that uses only Python itself, so a broken library stops the paper but not the checker.
- Supabase starts it five times a day. It has no GitHub schedule, because GitHub pauses schedules after 60 days without
  changes, and the checker is what switches the daily job back on.
- Results are kept in Supabase for 60 days, behind the same private key. The notebook shows the latest and the last 14 days.
- The same problem is emailed once a day, and not at all if the daily run has already emailed it.

## Consequences
- If Supabase or its key stops, the checker stops too. The notebook then says "No recent check" instead of "Healthy".
- "Sent" means the email server accepted the paper. It cannot see whether the email landed in spam.
- An existing notebook needs `notebook/schema.sql` and `notebook/morning-start.sql` run again.
