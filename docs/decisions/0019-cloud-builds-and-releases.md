# 0019 GitHub Actions builds the paper daily, checks changes and publishes releases

- Status: accepted (replaces the "tests only" part of 0008)
- Date: 2026-12-30
- Decided by: you asked for CI/CD, and for the paper to run around the clock for free with no computer on

## Decision
- `ci.yml`: lint, tests on three Python versions, and a sample edition that must have five pages.
- `daily.yml`: builds the real paper each morning, with two later retries that do nothing if it exists.
  The database travels between runs in the Actions cache, so stories do not repeat.
- `release.yml`: a tag such as `v1.0.0` publishes a release after all checks pass.
- `aoc sync` (hourly timer, `aoc schedule install --cloud`) downloads missing PDFs to this machine with `gh`.
- Only artifacts built by this repository's own main branch are accepted, and each PDF is checked first.

## Consequences
- The repository is public, so signed-in GitHub users can download the PDFs. They hold public news only.
- GitHub starts scheduled runs late at busy times, keeps PDFs for 90 days, and switches schedules off after
  60 days without repository activity. `aoc health` reports that; one command turns it back on.
- If the cache is ever evicted, issue numbers restart and a story could appear twice.
- Cloud email needs a Gmail App Password stored as a GitHub secret. It is optional.
