# 0030 AI year by year, on the page

- Status: accepted (extends 0028)
- Date: 2026-12-31
- Decided by: you want the Worth reading page to have a column of years, from the latest at the top back to 2000, with reading and links

## Decision
- **Worth reading** opens with a column of years. The picked year shows its reading beside it, on a phone too.
- The list is `site/timeline.json`: 135 items, chosen by hand. Each month was checked against arXiv, the maker's own feed or page,
  or Wikipedia. Disputed claims say so.
- It grows by itself. A story in the daily paper is also kept for its year when it is a lab's own new model, or when at least four
  newsrooms told it. `nb_moments` in Supabase collects them.

## Consequences
- The choice of items is a judgement. Lines can be added to or removed from the file at any time.
- The rule for new items looks at titles, so it can miss one or add a smaller one.
