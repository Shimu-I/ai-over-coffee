# Patch 004 - Schedule, health checks and recovery

- Date: 2026-12-14
- Requires: 003

## What changed
- `scripts/aoc schedule install | uninstall | status`: three systemd user timers with catch-up
  after sleep or shutdown (decision 0015). `--dry-run` shows everything first.
- `scripts/aoc daily` and `scripts/aoc tick`: the unattended jobs, with exit codes, retries, a
  one-at-a-time lock and a catch-up for a missed morning edition (decision 0016).
- `scripts/aoc health [--notify]`: ten checks and a once-a-day alert email (decision 0017).
- `scripts/aoc housekeeping`: removes old PDFs, articles and logs per `retention` settings.
- Logging to `logs/aoc.log` with rotation; `doctor` now reports the schedule and linger.
- New living docs: `docs/features.md` (what the paper does today) and `docs/ideas.md` (future ideas).

## How it was tested
Unit tests for every part. The schedules and all six unit files were checked with the real
`systemd-analyze` (including the Asia/Dhaka time zone and a deliberately broken control file).
`systemctl` calls go through a recorded fake: order of commands, idempotent re-install, clean
uninstall, refusal when systemd or the project folder is missing. The daily job was run end to end
against a local fake news server and fake mail server: success, network down, temporary and permanent
send failures, email not set up, missed-morning catch-up and the lock.

## Not tested here (needs your machine)
Actually enabling the timers, a real reboot, suspend and resume, and the project drive being mounted
at 06:30. Steps to check are in `docs/features.md` under "Check the schedule yourself".

## Commit message
`feat: automatic morning schedule, health checks and recovery (patch 004)`
