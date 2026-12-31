# Engineering decisions

The choices that shaped AI Over Coffee: what we picked, what else was possible, why, and what it costs.
This is the overview. The dated record of each decision is in [decisions/](decisions/).

## What we had to work with

- It must be free: no paid services or subscriptions.
- It must run every day with nobody watching and no computer left on.
- It must be honest: every story traces back to a real source.
- It must be exactly five pages, and pleasant to read.

## The decisions

### 1. GitHub Actions instead of a server

- **Other options:** a rented server, or a computer at home.
- **Why:** it is free for public repositories and needs no upkeep. The job runs for about a minute a day, so a server would
  sit idle.
- **Cost:** runs can start late, and schedules pause after 60 days without changes to the repository. Two backup runs cover a
  missed start. Records: [0019](decisions/0019-cloud-builds-and-releases.md),
  [0016](decisions/0016-unattended-runs-exit-codes-and-locking.md).

### 2. Rules instead of an AI model

- **Other options:** a paid AI service, or a small model on the computer.
- **Why:** rules are free, give the same result every time, and cannot invent facts. Summaries are the publishers' own
  opening sentences.
- **Cost:** summaries read less smoothly, and questions can feel general.
  Record: [0013](decisions/0013-quote-dont-rewrite-and-never-repeat.md).

### 3. SQLite instead of a database server

- **Other options:** a hosted database, or plain files.
- **Why:** one program writes to it once a day. A single file needs no setup, and it can be carried between runs.
- **Cost:** in the cloud it lives in GitHub's cache, which could be lost.
  Record: [0002](decisions/0002-stack-and-constraints.md).

### 4. ReportLab instead of HTML turned into a PDF

- **Other options:** WeasyPrint.
- **Why:** it installs with `pip` alone, builds quickly, and gives exact control, which a fixed five-page design needs.
- **Cost:** the design is written in Python, so changing it takes code.
  Records: [0009](decisions/0009-pdf-with-reportlab.md), [0018](decisions/0018-five-pages-no-games.md).

### 5. Feeds and sitemaps, only where robots.txt allows

- **Other options:** scraping web pages.
- **Why:** feeds are made for reading by programs, they rarely break, and using them respects the publishers.
- **Cost:** some sources are left out, such as The Register and Google News.
  Records: [0014](decisions/0014-parallel-collection-failures-are-data.md),
  [0020](decisions/0020-worldwide-sources-and-balance.md).

### 6. A balance of subjects, not only the highest scores

- **Other options:** print the top-scoring stories.
- **Why:** on a busy day one company would fill the paper. Places are kept for computer vision, LLMs, agents, NVIDIA, a
  frontier lab and news from outside the US.
- **Cost:** a lower-scoring story sometimes takes the place of a higher one.
  Record: [0020](decisions/0020-worldwide-sources-and-balance.md).

### 7. A separate notebook page for answers

- **Other options:** only form fields in the PDF, or a full web application with accounts.
- **Why:** a PDF saves on one device and reports nothing back. An application with accounts is far more than one reader needs.
  A static page with a small database is free and works on any device.
- **Cost:** what is typed in the PDF does not reach the reports.
  Record: [0021](decisions/0021-reading-notebook-and-reports.md).

### 8. A private link instead of a password

- **Other options:** sign-in with email or Google.
- **Why:** one tap from the email opens the notebook. The key is long and random, only its fingerprint is stored, and it is
  never in the PDF, because PDFs of a public repository can be downloaded by others.
- **Cost:** forwarding the email shares your answers. The papers themselves need no key.
  Record: [0021](decisions/0021-reading-notebook-and-reports.md), [0026](decisions/0026-open-reading.md).

### 9. Links instead of QR codes

- **Other options:** keep the QR codes from the first design.
- **Why:** the paper is read on a screen, where a tap is easier than scanning.
- **Cost:** a printed copy has no quick way to open a story.
  Record: [0018](decisions/0018-five-pages-no-games.md).

### 10. A shuffled photo rotation instead of a random pick

- **Other options:** pick any photo each day.
- **Why:** a true random pick can repeat yesterday's photo. Shuffling uses every photo once before any returns, and the date
  decides the photo, so building a day again gives the same one.
- **Cost:** none that a reader would notice.
  Record: [0022](decisions/0022-photo-covers-and-subject-lines.md).

### 11. Few libraries

- **Other options:** a web framework, a feed reader, an email library.
- **Why:** four small libraries mean fewer updates and fewer things that can break while nobody is watching. Python's
  standard library does the rest.
- **Cost:** more of our own code, such as the feed reader, which needs its own tests.
  Record: [0002](decisions/0002-stack-and-constraints.md).

### 12. Send once, and never send something broken

- **Other options:** build and send in one step.
- **Why:** the PDF is checked before it is sent, and marked as sent only when the mail server accepts it. A retry can then
  never send it twice. A second copy only goes out when someone asks for it.
- **Cost:** if a check fails, there is no paper that day until it is fixed.
  Record: [0011](decisions/0011-email-secrets-and-no-duplicates.md).

## Choices we changed

| First | Now | Why |
|---|---|---|
| Three pages | Exactly five | More room for news, research and questions |
| Word search and quiz | Brainstorming questions | The games were not wanted |
| QR codes | Links | The paper is read on a screen |
| Timers on one laptop | GitHub Actions, with the laptop optional | The paper must arrive with the laptop off |
| GitHub only ran tests | GitHub builds and sends the paper | The same reason |
| The same drawn cup every day | A new photo every day | The front page looked the same each morning |
| Subject line with the date | The lead story and a question | A reason to open the email |
