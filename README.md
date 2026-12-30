# AI Over Coffee

*The AI world, one morning at a time.*

A quiet, local system that collects AI and ML news from public RSS feeds into
SQLite, picks what matters, and emails you a short editorial PDF each morning:
three A4 pages with the day's headlines, one idea explained, and a daily brief
(a word search, a to-do list of ten and five things to study).

## First run

```bash
scripts/aoc doctor              # checks packages, fonts and the PDF engine
scripts/aoc setup               # email settings (asks for a Gmail App Password)
scripts/aoc sample --send       # emails a test PDF built from made-up stories
scripts/probe_sources.py        # which news feeds work from this machine
scripts/aoc collect             # fetch the news
scripts/aoc preview --send      # real news, emailed, without using up the stories
scripts/aoc brew --send         # collect + build today's edition + email it
```

Everything runs through `scripts/aoc`, which uses the project's own `.venv`.
Run `scripts/aoc --help` for the full list, or try `scripts/aoc quiz` for a coffee break.

## Run it by itself

```bash
scripts/aoc schedule install --dry-run   # see exactly what will be created
scripts/aoc schedule install             # hourly collection, 06:30 edition, 08:00 health check
loginctl enable-linger $USER             # so it also runs while you are logged out
scripts/aoc schedule status              # next and last runs
scripts/aoc health                       # is everything healthy?
```

A run missed while the laptop was off or asleep happens as soon as it is back. You only hear
from it by email when something needs you.

## Where to look

| You want | Read |
|---|---|
| The folder layout and rules | [docs/STRUCTURE.md](docs/STRUCTURE.md) |
| Why things are the way they are | [docs/decisions/](docs/decisions/) |
| What each patch changed | [docs/patches/](docs/patches/) |
| What it does today | [docs/features.md](docs/features.md) |
| What is coming next, and ideas | [docs/roadmap.md](docs/roadmap.md), [docs/ideas.md](docs/ideas.md) |
| Which patches you applied, committed and pushed | `scripts/aoc patches` (ledger in `.patch-history/`, git-ignored) |

## Updating

Each update is `aoc-patch-NNN.zip`. Unzip it somewhere outside the project and run:

```bash
bash aoc-patch-NNN/apply.sh --push
```

It finds the project, backs up what it replaces, never touches your secrets, data
or edited config, runs the tests, rolls back if they fail, deletes the zip and
prints the git commands (or runs them with `--push`).

## Honest limits

Feeds fail, laptops sleep and sites change. This system makes failures visible
and recovers where it can; it does not promise that no story is ever missed.
Summaries are the publishers' own opening sentences, never rewritten, and the
"why it matters" lines are rule-based. Always check the original source.
