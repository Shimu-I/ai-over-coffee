# 0025 Every past paper stays readable, with a clear file name

- Status: accepted (extends 0021 and 0023)
- Date: 2026-12-31
- Decided by: you asked for the number, date and title in the file name, a way back to any day, and a simple menu

## Context
GitHub deletes each PDF after 90 days, and the notebook could only go back 60 papers. File names held only a date.

## Decision
- A paper's file is named `No. 3, 1 January 2027, Main headline.pdf`. Characters a system refuses are left out, and long
  headlines are cut at a word. Files with the old name are still recognised.
- Each PDF is stored in Supabase, readable only with the private key. The daily run adds it, and the health check adds any
  that were missed.
- The notebook has three parts: Today, My progress and Past papers.

## Consequences
- A PDF takes about 0.3 MB, so a year takes about 110 MB. Supabase's free 500 MB lasts about four years.
- An existing notebook needs `notebook/schema.sql` run again.
