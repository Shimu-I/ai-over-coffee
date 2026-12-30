# 0008 GitHub Actions runs the tests only

- Status: Superseded by 0019
- Date: 2026-11-25
- Decided by: assistant recommendation, you asked whether to connect Actions

## Context
You asked whether to connect GitHub Actions. The newspaper needs your email
password, runs on a schedule, and is meant to be local, quiet and free.

## Decision
- Add one workflow, `.github/workflows/tests.yml`, that runs the unit tests on
  every push and pull request (Python 3.12, read-only permissions, no secrets).
- Do **not** run the newspaper itself in Actions: it would need your Gmail
  app password stored on GitHub, scheduled runs there can start late, and it
  would stop being a local-first system.
- Do not use the workflow templates GitHub suggests (Django, Anaconda, PyPI
  publish and so on); they do not fit this project.

## Consequences
Every push gets a pass/fail check at no cost. Delete the workflow file if you
ever want it gone; nothing else depends on it.
