# AI Over Coffee

*The AI world, one morning at a time.*

[![CI](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/ci.yml/badge.svg)](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/ci.yml)
[![Daily edition](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/daily.yml/badge.svg)](https://github.com/Shimu-I/ai-over-coffee/actions/workflows/daily.yml)

## Screenshots

| Front page | Understanding AI |
|---|---|
| ![Front page with the lead story and four more](docs/images/page-1-front-page.png) | ![One idea explained, and five things to study](docs/images/page-3-understanding.png) |

| Research radar | Think it over |
|---|---|
| ![Five new papers](docs/images/page-4-research.png) | ![Six questions with boxes to type in, and ten to-dos to tick](docs/images/page-5-think-it-over.png) |

The front page changes its photo every day:

![Three front pages, each with a different coffee photo](docs/images/front-page-photos.jpg)

The reading notebook on a phone, and its dashboard:

<img src="docs/images/notebook-phone.jpg" alt="The notebook, with a cup that fills as you read and the day's totals" width="280"> <img src="docs/images/notebook-dashboard.jpg" alt="The dashboard, with days active and totals" width="280">

The stories in these pictures are made up.

## Project summary

AI Over Coffee reads 46 public sources from around the world every morning, picks the AI news and research
that matter, and emails them as a designed five-page PDF. It runs on free services with nobody watching over it
and no computer left on. An optional web notebook saves your answers and what you read, and reports back
each week and month.

## Tech stack

| Part | Built with |
|---|---|
| Application | Python 3.12 or newer, mostly the standard library |
| Storage | SQLite for articles and editions |
| PDF | ReportLab and Pillow, checked with pypdf |
| Settings | YAML (PyYAML) |
| Automation, CI/CD | GitHub Actions, Dependabot, Ruff, unittest |
| Email | SMTP with a Gmail App Password |
| Notebook (optional) | Plain HTML, CSS and JavaScript on GitHub Pages, with PostgreSQL on Supabase |

## Problem and solution

**The problem.** AI news is spread over dozens of labs, archives and news sites in many countries. Following it
means endless scrolling, reading the same story five times, and still not knowing what you missed.

**The solution.** One short paper with a fixed length. It gathers everything, merges the same news told by
different outlets, ranks what is left by open rules, and stops at five pages. Every story links to its original.
The last page asks you to think about what you read, and the notebook shows whether you are keeping up.

## Features

- **Worldwide coverage**: labs such as OpenAI, Anthropic, Google, Meta, xAI, DeepSeek, Mistral and NVIDIA; arXiv
  papers; and press from the US, Europe, China, Korea, India and Africa.
- **Balanced subjects**: on any day that has them, a paper each on computer vision, LLMs, agents and machine learning,
  plus news on NVIDIA, a frontier lab and the world outside the US.
- **A new look every day**: 34 coffee photos take turns on the front page, never the same one two days running.
- **An email worth opening**: the lead story and a question in the title, and the day's photo at the top.
- **Exactly five A4 pages**: front page, more stories, one idea explained, research, and questions.
- **Tap to read**: every story, paper and study item opens its original.
- **No repeats**: one event is one story, and a printed story never comes back.
- **Questions you can answer**: type and tick in the PDF itself, or in the notebook, which saves as you type.
- **A cup that fills as you read**: in the notebook, each story you read drops a bean into the cup.
- **Open to everyone**: anyone can read the notebook without an account. Your own answers and marks stay behind your key.
- **AI, year by year**: over 130 breakthroughs, models and big news since 2000, each with a link, and it keeps growing.
- **Older news worth reading**: the notebook adds a few strong stories from recent weeks and one landmark in AI each day.
- **Every past paper**: open any earlier day from the notebook, with its answers and its PDF. Each file is named with the
  paper's number, date and main headline.
- **A reading dashboard**: days active, days in a row, totals, a calendar, and a record of every month and year.
- **Reading reports**: read, postponed and missed stories, by subject, every week and month (needs the notebook).
- **A health check**: five times a day it checks that the paper was sent and that everything around it works. The notebook
  shows the result, and you get an email if something is wrong.
- **Runs by itself**: built in the cloud each morning, retried if it fails, and copied to your computer when it is online.

## Limitations

- Summaries are the publishers' own opening sentences, not rewritten, and some sources give none.
- "Why it matters" and the questions come from rules and templates, not from an AI model, so they can feel general.
- Ranking is automatic. It can miss a story or misjudge one.
- Only English-language sources are read, and only what they publish openly.
- The notebook counts what you open or mark there. It cannot see stories opened straight from the PDF or email.
- Typing in the PDF needs an app that supports PDF forms, and you have to save the file.
- GitHub can start the morning run late, keeps each PDF for 90 days (the notebook keeps them for good), and pauses schedules after 60 days without
  repository activity. In a public repository, signed-in GitHub users can download the PDFs.

## Future work

- An interest dial, to see more of the subjects you care about
- Follow-ups, marked as updates when a story you read develops
- Optional summaries from a small AI model on your own computer
- Search across past editions, and flashcards from the study list

More in the [roadmap](docs/roadmap.md) and [ideas](docs/ideas.md).

## Contributions

- **[Shimu-I](https://github.com/Shimu-I)**: idea, direction, product decisions and testing
- **Claude** (Anthropic): code, design and documentation, working with Shimu-I in Claude Code

## Documentation

- **[Guide](docs/GUIDE.md)**: why it is needed, how to use it each day and how it works
- **[The 6:00 start](docs/MORNING-KEY.md)**: how to make, replace and test its GitHub key
- **[Software architecture](docs/ARCHITECTURE.md)**: the parts, the data and how they fit together
- **[Engineering decisions](docs/ENGINEERING-DECISIONS.md)**: what we chose, and why
- **[Problems and solutions](docs/PROBLEMS-AND-SOLUTIONS.md)**: what went wrong, and how we fixed it

## Reproduction

To run your own copy, follow **[docs/REPRODUCTION.md](docs/REPRODUCTION.md)**. The rest of the documentation starts at
[docs/README.md](docs/README.md).
