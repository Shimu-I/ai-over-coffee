# Patch 003 - First edition end to end: collect, rank, 3-page PDF, email

- Date: 2026-12-05
- Requires: 002

## What changed
- **Collect:** parallel feed fetching and tolerant parsing into SQLite (decision 0014).
- **Choose:** deduplication, a transparent importance score, extractive summaries,
  rule-based "why it matters", never repeating a printed story (decision 0013).
- **Learn:** `config/learning.yaml` with 20 concepts and real study links, quiz,
  habits and puzzle words; a word search made from the day's headlines; ten to-dos;
  five things to study (decision 0012).
- **Print:** a three-page A4 PDF with ReportLab, checked after it is built (decision 0009).
- **Send:** SMTP email with retries, no duplicates, private secrets (decision 0011).
- **Commands:** `doctor`, `setup`, `collect`, `edition`, `preview`, `sample`, `brew`,
  `retry`, `quiz`, `check-links` (run `scripts/aoc --help`).
- Settings now have defaults in code (decision 0010). Database schema v2.

## How it was tested
Unit tests for every stage, plus an end-to-end test that collects from a local
fake news server, builds the PDF, "sends" it through a fake mail server, refuses
to send it twice, and retries after a failed send. Edge cases covered: hostile
text in headlines, a 90-word headline, an empty news day, a failed rebuild, a
v1 to v2 database upgrade, secrets on a drive that ignores permissions.
The PDF was inspected visually at 1.25x.

## Not tested here (needs your machine)
Real feeds over your network, a real Gmail login, a phone scanning the QR codes,
and how the fonts look beyond Liberation or DejaVu. `scripts/aoc doctor`, `sample`,
`check-links` and `preview` are the checks for these.

## Commit message
`feat: first edition end to end, from news collection to emailed PDF (patch 003)`
