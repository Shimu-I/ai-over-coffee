# 0016 Unattended runs: exit codes, retries and one-at-a-time

- Status: accepted
- Date: 2026-12-14
- Decided by: assistant

## Decision
- `aoc daily` and `aoc tick` end with a code systemd understands: **0** done, **1** temporary
  trouble (network down, mail server unreachable), **3** needs a human (email not set up, login
  rejected, the paper cannot be built).
- The daily service retries on code 1 every 5 minutes, at most 6 times an hour, and never retries
  on code 3, so a wrong password cannot hammer Gmail.
- If every news source fails (usually no network), no edition is built, so it is never based on
  stale news; it is retried.
- A built edition is kept. A later run sends it instead of rebuilding it, and an edition is never
  emailed twice.
- A lock file (`data/aoc.lock`) allows one unattended job at a time, so a retry and the hourly tick
  can never send the same email together. If the drive cannot lock files, jobs still run.
- Every step is written to `logs/aoc.log` (1 MB x 5 files, rotated). Old PDFs, articles and logs are
  removed by housekeeping according to the retention settings.

## Consequences
Temporary problems fix themselves quietly; permanent ones stop and say so.
