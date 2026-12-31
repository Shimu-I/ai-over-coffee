# 0028 Older news worth reading, on the page only

- Status: accepted (extends 0020 and 0023)
- Date: 2026-12-31
- Decided by: you want the paper to hold only fresh news, and older news that is worth reading on the interactive page

## Decision
- The PDF and the email keep to news from the last two days.
- The page adds up to four strong stories from the last 45 days. They are chosen by source, coverage and subject, not by age,
  and only if they were never in the paper or on the page before.
- It also shows one landmark a day from a list of 40 papers. Their titles, years and links were checked against arXiv.

## Consequences
- On quiet days there can be fewer than four stories.
- The landmarks start again after 40 days. Adding lines to `config/landmarks.yaml` makes the round longer.
