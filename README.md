# AI Over Coffee

*The AI world, one morning at a time.*

A quiet, local system that collects AI and ML news from public RSS feeds into
SQLite, picks what matters, and emails you a short editorial PDF each morning.
Built one tested step at a time.

## Where to look

| You want | Read |
|---|---|
| The folder layout and rules | [docs/STRUCTURE.md](docs/STRUCTURE.md) |
| Why things are the way they are | [docs/decisions/](docs/decisions/) |
| What each patch changed | [docs/patches/](docs/patches/) |
| What is coming next | [docs/roadmap.md](docs/roadmap.md) |
| Which patches *you* applied, and when | `.patch-history/README.md` (local, git-ignored) |

## Quick start

```bash
scripts/aoc init-db          # create data/aoc.db and load sources
scripts/aoc status           # short summary
scripts/probe_sources.py     # check which feeds really work from this machine
```

## Updating

Each update is `aoc-patch-NNN.zip`. Unzip it and run:

```bash
bash aoc-patch-NNN/apply.sh ~/ai-over-coffee
```

It checks patches go in order, backs up what it replaces, never touches `.env`,
`data/` or your edited config, runs the tests, rolls back if they fail, and on
success deletes the zip and prints the git commands and commit message.

## Honest limits

Feeds fail, laptops sleep and sites change. This system makes failures visible
and recovers where it can; it does not promise that no story is ever missed.
