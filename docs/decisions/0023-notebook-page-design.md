# 0023 The notebook page: photos, a 3D cup, paper numbers and a dashboard

- Status: accepted (extends 0021 and 0022)
- Date: 2026-12-30
- Decided by: you found the page too plain, and asked for your photos, something interactive, a number on each paper and a
  read-only dashboard

## Decision
- The page uses the photos in `assets/covers`. The date decides which ones, so a day always looks the same and the next
  day looks different. Small web copies are made when the page is published and are not kept in the repository.
- A 3D cup at the top has one bean per story. Marking a story as read drops its bean in and the coffee rises. It is made
  with Three.js, cut down to the parts used and kept in `site/vendor`, because the page only runs its own scripts.
- The cup loads after the page works, rests when off the screen, and is left out on devices that cannot show it or that ask
  for less motion.
- Each paper has a running number ("No. 1") beside its date in the PDF, the email and the notebook. Previews and samples
  have none.
- The dashboard only reads. One new database function, `nb_stats`, counts each day's marks for the last year, and checks
  the private key like the others. A day counts as active if you read, postponed, answered or ticked anything.

## Consequences
- The page is heavier than before: about 143 kB more for the cup, plus the photos in view.
- A streak counts papers in a row, so a day without a paper does not break it.
- An existing notebook needs `notebook/schema.sql` run again to get the dashboard. Without it, the rest of the page works.
