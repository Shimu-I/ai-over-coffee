# 0011 Email by SMTP, secrets kept private, never sent twice

- Status: accepted
- Date: 2026-12-05
- Decided by: you asked for free email delivery and no hardcoded secrets

## Context
Email must be free, must not store passwords in the code or repository, must
recover from temporary failures and must not send an edition twice. Your
project lives on a mounted drive that ignores Unix permissions, so a `.env`
file there cannot be made private.

## Decision
- Send with Python's built-in SMTP over TLS. Gmail works with an App Password.
- `scripts/aoc setup` asks for the details and writes them with mode 600. The
  password is never printed or logged. If the project drive cannot keep a file
  private, the file goes to `~/.config/ai-over-coffee/env` instead.
- Only temporary problems (network, 4xx replies) are retried, with waits of
  10 and 30 seconds. A rejected login stops at once with a clear hint.
- An edition is marked `sent` only after the server accepts it; a failure while
  saying goodbye never causes a resend. A sent edition is never sent again
  unless you pass `--force`.
- A failed send keeps the PDF and is retried by `scripts/aoc retry`.

## Consequences
No secrets in git, no duplicate emails, and failures are visible and recoverable.
