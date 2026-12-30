# 0015 The schedule is three systemd user timers that catch up after sleep or shutdown

- Status: accepted
- Date: 2026-12-14
- Decided by: you asked for a persistent schedule that recovers after a reboot; assistant chose the mechanics

## Context
The paper must arrive every morning without you starting anything, even if the laptop was
off or asleep at 06:30, and it must come back by itself after a reboot.

## Decision
`scripts/aoc schedule install` creates three timers in `~/.config/systemd/user/`, built from
`config.yaml` and checked with `systemd-analyze` before anything is written:

| Job | When | What it does |
|---|---|---|
| `aoc-tick` | hourly, at :07 | collect news, send anything unsent, and build the morning edition if it is overdue |
| `aoc-daily` | edition_time (06:30, Asia/Dhaka) | collect, build, email, tidy up |
| `aoc-health` | health_check_time (08:00) | check everything; email only if something needs you |

- Timers use `Persistent=true`: a run missed while the machine was off or asleep happens as soon
  as it is back.
- The hourly tick is a second safety net: if the morning job failed or was missed, the next tick
  does it, until 14 hours after edition_time.
- Services start through `/bin/bash scripts/aoc`, so a drive mounted `noexec` still works.
- `loginctl enable-linger` is needed so timers run when you are not logged in; install says so.
- `schedule uninstall` removes only our files. `schedule status` shows next and last runs.

## Consequences
Nothing runs unless you install it, and it can be removed cleanly. A project folder on a drive that
is not mounted at 06:30 makes that run fail; the hourly tick and the health alert cover it.
