# Software architecture

How AI Over Coffee is built. For using it, read the [guide](GUIDE.md). For why it is built this way, read the
[engineering decisions](ENGINEERING-DECISIONS.md).

## The system at a glance

A Python program runs once each morning on GitHub's servers. It turns public news feeds into a PDF, emails it, and
hands the day's stories to a small web page. No server runs in between.

```mermaid
flowchart TD
  F[46 public sources] -->|feeds, sitemaps| P
  subgraph GH[GitHub Actions, once a day]
    P[Python program] <--> DB[(SQLite history)]
  end
  P -->|PDF| ART[GitHub artifact, 90 days]
  ART -->|kept for good| SB
  P -->|SMTP| MAIL[Your inbox]
  P -->|stories, questions, to-dos| SB[(Supabase)]
  ART -->|aoc sync| PC[Your computer, optional]
  MAIL -->|private link| WEB[Notebook page on GitHub Pages]
  WEB <-->|marks and answers| SB
  SB -->|weekly and monthly data| P
```

| Part | Job | Technology |
|---|---|---|
| Program | Collect, choose, lay out, send | Python 3.12+, ReportLab, Pillow, pypdf, PyYAML |
| History | Articles seen, editions printed, reports sent | SQLite, one file |
| Scheduler | Start the program each morning | GitHub Actions `cron` |
| Delivery | Send the paper and reports | SMTP with a Gmail App Password |
| Notebook page | Show an edition, take marks and answers | Plain HTML, CSS and JavaScript on GitHub Pages |
| Notebook storage | Keep marks and answers | PostgreSQL on Supabase |

## The daily run

`scripts/aoc daily` runs `run_daily` in `src/aoc/runner.py`:

```mermaid
sequenceDiagram
  participant G as GitHub Actions
  participant A as Program
  participant S as Sources
  participant N as Notebook storage
  participant M as Gmail
  G->>G: Stop if today's PDF already exists
  G->>A: Restore the history, start
  A->>S: Fetch feeds, eight at a time
  S-->>A: New articles
  A->>A: Merge, score, choose
  A->>A: Draw the PDF, reopen it and check it
  A->>N: Publish the edition's items
  A->>M: Send the paper
  A->>N: Read marks, if a week or month has ended
  A->>M: Send the report
  A-->>G: Exit code
  G->>G: Keep the PDF and the history
```

The order matters. The PDF is finished and checked before anything is sent. A problem with the notebook or a report is
logged but never stops the paper.

## The code

One folder per stage, all under `src/aoc/`:

| Stage | Files | What happens |
|---|---|---|
| Collect | `collectors/feeds.py`, `collect.py` | Fetches RSS, Atom, JSON and sitemaps in parallel. Records the result of every source |
| Clean and merge | `processing/text.py`, `dedupe.py` | Cleans text, normalises links, groups near-identical headlines |
| Score | `ranking/score.py` | Gives each story points, with every part of the number visible |
| Choose | `editorial/compose.py` | Joins reports of one event, balances subjects, assembles the edition |
| Learn | `learning/library.py` | Picks the idea, study list, questions, to-dos and email subject from `config/learning.yaml` |
| Draw | `pdf/render.py`, `fonts.py`, `covers.py` | Draws five fixed A4 pages, the form fields and the day's photo |
| Build | `editorial/pipeline.py` | Runs the steps above, checks the PDF and records the edition |
| Send | `delivery/deliver.py`, `mailer.py`, `template.py`, `reports.py` | Writes and sends the emails, with retries |
| Notebook | `notebook.py` | Publishes editions, reads marks and works out the reports |
| Watch | `monitoring/health.py`, `doctor.py`, `maintenance.py` | Health checks, setup checks and tidying |
| Run | `runner.py`, `scheduler.py`, `cloud.py`, `cli.py` | Unattended jobs, local timers, PDF download, commands |

### How a story is scored

| Part | Points |
|---|---|
| Source reliability, from 1 to 5 | Up to 3 |
| Freshness, which halves every 18 hours | Up to 2.5 |
| Other outlets with the same story | 1 each, up to 3 |
| Subject words, such as a release, a known lab or research | Up to 3 in total |
| Speculation, round-ups and marketing | Points taken away |

Promotions, clickbait and shopping lists cannot reach the front page at all.

### How two reports become one story

1. The same link from two sources is stored once.
2. Headlines that share most of their words are grouped.
3. Reports that share the day's rare words, such as names and amounts, are joined as one event. The best-scoring one
   is printed and the others are credited.

A story close to one already printed is dropped as a repeat.

### How the page count stays at five

Each page is a set of fixed areas. Text is made smaller to fit its area, and then shortened. If a page still does not fit,
the edition is built again with fewer stories. The finished file is reopened, and the run fails if it is not five
readable A4 pages.

## Data

### History (SQLite, `data/aoc.db`)

| Table | Holds |
|---|---|
| `sources` | Each source, its last success and how often it has failed in a row |
| `articles` | Every article seen, and the edition it was printed in |
| `article_seen` | Other sources that listed the same link |
| `collection_runs` | The result of each fetch |
| `editions` | Each edition's status, PDF path and digest (stories, email subject, photo) |
| `delivery_log` | Every attempt to send |
| `reports` | Weekly and monthly reports already sent |

`db.py` upgrades the tables by itself with numbered migrations. In the cloud, the file is carried from one run to the
next in the GitHub Actions cache.

### Notebook (PostgreSQL, `notebook/schema.sql`)

| Table | Holds |
|---|---|
| `notebook.owner` | The SHA-256 fingerprint of the private key |
| `notebook.editions` | One row a day with its stories, questions and to-dos |
| `notebook.marks` | One row per mark or answer |

The page cannot reach these tables directly. It can only call five functions, and each one checks the key first:
`nb_days`, `nb_range`, `nb_stats`, `nb_save` and `nb_publish`.

## The notebook page

`site/` is a static page with no framework. The page itself holds no news, answers or keys.

- `scripts/site_photos.py` makes small web copies of the photos each time the page is published. The date decides which ones
  an edition shows.
- The cup is seven pictures of a 3D cup, from empty to full, in `site/cup/`. The browser only moves and fades them. The 3D cup itself
  is in `design/cup/`, and `scripts/cup_pictures.py` takes the pictures again after a change.
- The page asks for everything it needs at the same time, and counts the dashboard only when it is opened.
- The key arrives in the part of the link after `#`, which browsers do not send to the web server. The page stores it on
  the device and removes it from the address bar.
- Each change is kept on the device first, then sent. If sending fails, it is tried again later.
- Headlines and answers are drawn as plain text, so nothing in them can run as code. A content security policy also
  blocks scripts from other sites.

## Security

| Risk | Protection |
|---|---|
| Passwords in a public repository | They are GitHub secrets in the cloud, and a private file on a computer |
| A stranger opening the notebook | A long random key, checked in the database. Only its fingerprint is stored |
| The key leaking through a public PDF | The key is only in the email, never in the PDF |
| A fake PDF from someone's fork | `aoc sync` accepts only files built by this repository's own main branch, and checks each one |

One risk remains: whoever has the email link can read and change the notebook.

## When something fails

| Failure | What happens |
|---|---|
| One source is down | It is logged, and the others carry on |
| Every source is down | No paper is built from old news. The run ends as "try again" |
| Mail server is busy | Tried again after 10 and 30 seconds |
| Login is rejected | Stops at once, because trying again cannot help |
| Notebook is down | The paper is still sent |
| GitHub misses the morning run | Two later runs try again, and do nothing if the paper exists |

Exit codes: `0` done, `1` temporary trouble, `3` needs a person.

## Automation

| Workflow | Runs on | Does |
|---|---|---|
| `ci.yml` | Every push and pull request | Lint, tests on Python 3.12, 3.13 and 3.14, and a sample edition that must have five pages |
| `daily.yml` | Six times a day, or by hand | Builds and sends the paper once, and emails the error if it fails |
| `health.yml` | Five times a day from Supabase, or by hand | Checks the paper and the parts around it with `scripts/watch.py`, saves the result for the notebook, and emails problems |
| `pages.yml` | Changes to `site/` or the photos | Publishes the notebook page |
| `release.yml` | A version tag | Runs all checks and publishes a release |

Dependabot opens a pull request when a library has an update.

## Known limits

- If GitHub's cache is lost, issue numbers restart and a story could appear twice.
- A day that is built again is not downloaded again by `aoc sync` if that day's PDF is already on the computer.
- The notebook is made for one reader. It has one key and no accounts.
- The program needs Linux when it runs on your own computer.
