# 0027 Built to run for years

- Status: accepted (extends 0024 and 0025)
- Date: 2026-12-31
- Decided by: you want it to keep working for a long time

## Context
Some parts were fine for months but not for years: free storage that fills up, a list that got slower with each paper, a
paper number kept only in a cache, and answers with no second copy.

## Decision
- The list of papers has its own small columns, and the page draws a month only when it is opened.
- The notebook stops taking PDFs at 450 of its free 500 MB, so a full disk never stops the paper or your answers.
- The health check warns once a week about the key's end, the space and news sources that stopped.
- If the history on GitHub is lost, the paper's number continues from the notebook.
- The monthly report has your marks and answers attached. If the storage is down, the daily run emails you.
- Libraries stay within their current major version until an update has been tested.

## Consequences
- With ten years of papers in a test database, every request took 30 milliseconds or less.
- The space lasts about four years at 0.3 MB a day. After that, old PDFs must be removed or the plan changed.
- A lost history can let a story from the last days appear a second time.
