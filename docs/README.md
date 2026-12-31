# AI Over Coffee - documentation

Everything here is numbered so the story reads in order.

| Folder / file | What it holds |
|---|---|
| [GUIDE.md](GUIDE.md) | **Start here**: why this exists, how to use it each day, and how it works |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How the software is built: parts, data, security and failures |
| [ENGINEERING-DECISIONS.md](ENGINEERING-DECISIONS.md) | The main choices, the alternatives, and what each costs |
| [PROBLEMS-AND-SOLUTIONS.md](PROBLEMS-AND-SOLUTIONS.md) | What went wrong while building it, and how it was solved |
| [STRUCTURE.md](STRUCTURE.md) | The folder layout and the rules for where things go |
| [REPRODUCTION.md](REPRODUCTION.md) | How to run your own copy, step by step |
| [MORNING-KEY.md](MORNING-KEY.md) | How to make, replace and test the key for the 6:00 start |
| [decisions/](decisions/) | One short file per decision we took, numbered `NNNN-slug.md` |
| [patches/](patches/) | One file per patch, numbered `NNN-slug.md`: what changed, how it was tested |
| [features.md](features.md) | What the paper does today, and how to check the schedule yourself |
| [roadmap.md](roadmap.md) | What is planned next (a plan, not a promise) |
| [ideas.md](ideas.md) | Parking lot of future ideas, not scheduled |

## Conventions

- `features.md` and `ideas.md` are living documents: updated in place, not numbered.
- Decision files are numbered from `0001` with no gaps. Never rewrite history:
  if a decision changes, add a new file and mark the old one `Superseded by`.
- Every patch ships its own note in `patches/` and any new decisions in
  `decisions/`. A test checks the numbering stays consecutive.
- Dates are `YYYY-MM-DD`.

## Decisions

- [0001 Project identity and goals](decisions/0001-project-identity-and-goals.md)
- [0002 Stack and constraints](decisions/0002-stack-and-constraints.md)
- [0003 Updates arrive as numbered patch zips](decisions/0003-updates-as-numbered-patch-zips.md)
- [0004 Sources are candidates until probed](decisions/0004-sources-are-candidates-until-probed.md)
- [0005 Folder structure and docs convention](decisions/0005-folder-structure-and-docs.md)
- [0006 The apply script cleans up and keeps a local journal](decisions/0006-apply-script-cleanup-and-journal.md)
- [0007 The apply script finds the project, can delete, can push, and keeps a ledger](decisions/0007-applier-detects-project-deletes-and-keeps-a-ledger.md)
- [0008 GitHub Actions runs the tests only](decisions/0008-github-actions-runs-tests-only.md)
- [0009 The PDF is laid out with ReportLab](decisions/0009-pdf-with-reportlab.md)
- [0010 Defaults live in code; config files only override](decisions/0010-defaults-in-code-config-overrides.md)
- [0011 Email by SMTP, secrets kept private, never sent twice](decisions/0011-email-secrets-and-no-duplicates.md)
- [0012 Every edition has three pages, ending in the daily brief](decisions/0012-three-pages-and-the-daily-brief.md)
- [0013 Stories are quoted, not rewritten, and never repeated](decisions/0013-quote-dont-rewrite-and-never-repeat.md)
- [0014 Collection is parallel and one bad source never stops it](decisions/0014-parallel-collection-failures-are-data.md)
- [0015 The schedule is three systemd user timers that catch up after sleep or shutdown](decisions/0015-systemd-user-timers-with-catch-up.md)
- [0016 Unattended runs: exit codes, retries and one-at-a-time](decisions/0016-unattended-runs-exit-codes-and-locking.md)
- [0017 Health checks, quiet alerts and an honest promise about coverage](decisions/0017-health-checks-alerts-and-honest-coverage.md)
- [0018 Every edition has exactly five pages, no games, and ends with questions](decisions/0018-five-pages-no-games.md)
- [0019 GitHub Actions builds the paper daily, checks changes and publishes releases](decisions/0019-cloud-builds-and-releases.md)
- [0020 Worldwide sources, balanced subjects, and one story per event](decisions/0020-worldwide-sources-and-balance.md)
- [0021 A private reading notebook, with weekly and monthly reports](decisions/0021-reading-notebook-and-reports.md)
- [0022 A different front-page photo each day, and a subject line from the news](decisions/0022-photo-covers-and-subject-lines.md)
- [0023 The notebook page: photos, a 3D cup, paper numbers and a dashboard](decisions/0023-notebook-page-design.md)
- [0024 A health checker that watches the daily paper](decisions/0024-health-checker.md)
- [0025 Every past paper stays readable, with a clear file name](decisions/0025-past-papers-and-file-names.md)
- [0026 Anyone can read the notebook; only the owner can change it](decisions/0026-open-reading.md)
- [0027 Built to run for years](decisions/0027-built-to-run-for-years.md)
- [0028 Older news worth reading, on the page only](decisions/0028-older-news-on-the-page.md)
- [0029 A fast page: pictures of the cup, a menu at the top, and progress for every year](decisions/0029-a-fast-page.md)
- [0030 AI year by year, on the page](decisions/0030-ai-year-by-year.md)

## Patches

- [001 Project skeleton, config, SQLite schema and source probe](patches/001-project-skeleton.md)
- [002 Folder rules, docs, ledger and a smarter apply script](patches/002-structure-docs-applier.md)
- [003 First edition end to end: collect, rank, 3-page PDF, email](patches/003-first-edition-end-to-end.md)
- [004 Schedule, health checks and recovery](patches/004-schedule-health-and-recovery.md)
- [005 Five-page redesign, brainstorming questions, cloud runs and CI/CD](patches/005-five-pages-cloud-and-pipelines.md)
