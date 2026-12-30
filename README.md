# AI Over Coffee

*The AI world, one morning at a time.*

A quiet system that collects AI, machine learning and deep learning news and research from 44 public
sources around the world into SQLite, picks what matters, and turns it into a five-page PDF each morning: the
headlines, more stories, one idea explained, new research, and brainstorming
questions about what you just read.

[![CI](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/ci.yml/badge.svg)](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/ci.yml)
[![Daily edition](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/daily.yml/badge.svg)](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/daily.yml)

![Front page of a sample edition](docs/images/sample-front-page.png)

(The picture shows a sample edition with made-up stories.)

## What it covers

- **Labs and companies**: OpenAI, Anthropic, Google, Meta, xAI, DeepSeek, Mistral, Cohere, NVIDIA, Microsoft, Apple, Amazon, Hugging Face
- **Research**: arXiv papers on computer vision, language models, agents, machine learning and robotics, plus Hugging Face's daily picks
- **World press**: outlets covering the US, Europe, China, Korea, India and Africa

Tap any story, paper or study item to open the original. Add or remove sources in [config/sources.yaml](config/sources.yaml).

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
Run `scripts/aoc --help` for the full list.

## Run it for free, with no computer on

GitHub Actions builds the paper every morning (`.github/workflows/daily.yml`). To have the PDFs
arrive on your own machine whenever it is online:

```bash
scripts/aoc schedule install --cloud    # hourly check; saves to Documents/AI Over Coffee
scripts/aoc sync                        # or fetch them right now
scripts/aoc health                      # is the cloud run on, and are you up to date?
```

It needs the [GitHub CLI](https://cli.github.com) signed in (`gh auth login`). For email from the cloud, add the
repository secrets `AOC_SMTP_USER` and `AOC_SMTP_PASSWORD` (a Gmail App Password). GitHub keeps each PDF
for 90 days, and in a public repository any signed-in GitHub user can download them.

## Or run it on your own machine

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

## Releasing

```bash
git tag v1.0.0 && git push origin v1.0.0   # runs all checks, then publishes a release
```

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
