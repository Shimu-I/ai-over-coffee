# Patch 005 - Five-page redesign, brainstorming questions, cloud runs and CI/CD

- Date: 2026-12-30
- Requires: 004

## What changed
- A new five-page design (decision 0018). The cover's saucer ring shows the day's sources and its latte art
  is drawn from the date; the footer cup empties as you read.
- Brainstorming questions replace the word search and quiz.
- Better text: picture captions, cut-off sentences and lost closing quotes are fixed; the front page mixes sources.
- Mistral AI and Hugging Face Papers are now read. A paper picked on Hugging Face ranks higher.
- An HTML email in the same design, with the plain-text version kept. Database schema v3 stores its content.
- Daily cloud builds, `aoc sync`, `aoc schedule install --cloud`, `aoc daily --no-send` (decision 0019).
- CI, release and Dependabot workflows; ruff; current minimum versions of all packages.

## How it was tested
Unit tests for every part, including one to five headlines, quiet days, oversized text and every concept in the
library. Real news from this machine was built into an edition and checked by eye.

## Commit message
`feat: five-page redesign, brainstorming questions, cloud runs and CI/CD (patch 005)`
