# Guide

Why AI Over Coffee exists, how to use it each day, and how it works.
To set up your own copy, follow [REPRODUCTION.md](REPRODUCTION.md).

## Why it is needed

AI news never stops, and it is spread over company blogs, research archives and news sites in many countries.
Keeping up by scrolling has three problems:

- **It has no end.** You never know when you have seen enough.
- **It repeats.** Ten sites report the same event, while a good paper goes unnoticed.
- **It does not stick.** You read a lot, and a week later you cannot say what you learned or what you missed.

AI Over Coffee gives you one short paper each morning instead. It always has five pages, tells each event once, and
links every story to its original. The last page asks you to think about what you read, and a report each week and
month shows whether you are keeping up.

## How to use it each day

1. **Open the morning email.** The subject is "AI Over Coffee:", the day's lead story and a question about it. The PDF is attached.
2. **Read the front page first.** It holds the stories that scored highest. Tap a story to open the original.
3. **Open your notebook** with the **Mark stories and answer online** button in the email.
4. **Mark each story.** Opening a story from the notebook marks it as read. You can also tap **Read**, or
   **Postpone** to keep it for later. Tap the same button again to undo it.
   Each story you read drops a bean into the cup at the top. Read them all and the cup is full.
5. **Answer a question or two** and tick the to-dos you have done. Everything saves as you go.

Short of time? Read only the front page and postpone what looks interesting. Postponed stories stay listed at the
bottom of the notebook for 30 days. To go back to another day, use **Older**, **Newer** or the list at the top, where
each paper has its number and date.

### What is on each page

| Page | What you get |
|---|---|
| 1. Front page | The lead story and up to four more |
| 2. More stories | Other news worth knowing, and a chart of where the day's articles came from |
| 3. Understanding AI | One idea explained simply, and five things to study |
| 4. Research radar | Up to five new papers |
| 5. Think it over | Six questions about the day's stories, and ten to-dos |

### Notebook or PDF?

You can type and tick in both, but only the notebook counts towards your reports.

| | Notebook | Inside the PDF |
|---|---|---|
| Saves by itself | Yes | No, you save the file |
| Counts in your reports | Yes | No |
| Needs | A browser and a connection | An app that supports PDF forms, such as Adobe Acrobat Reader |

If the connection drops while the notebook is open, your changes stay on that device and are sent later.

### Read an earlier paper

Press **Past papers**. Every paper is there by month, with its number, date and main headline. **Open this day** shows that
day's stories and your answers. **PDF** opens the paper itself. **Older** and **Newer** at the top move one paper at a time.

### Older news worth reading

Press **Worth reading**. At the top is a column of years, from the latest at the top back to 2000. Press a year to see its breakthroughs, new models and
big news, each with a link. New ones are added by themselves.

Below it, **Picked for today** has a few strong stories from recent weeks that were not in your paper, one landmark in AI, and the
picks from the 30 days before.

### Your dashboard

Press **My progress**. **Your dashboard** shows how many days you were active, your longest run of days, your
totals, and a calendar with one cup for each day's paper. You cannot edit it. It counts what you do on the page, straight away.
**Month by month** below it keeps every month and year since your first paper.

### Is the paper healthy?

The label at the top of the notebook says **Healthy**, or how many problems were found. Press it to see each check and the
last 14 days. The check runs by itself at 06:45, 09:45, 12:45, 15:45 and 21:45 in Dhaka, and emails you when it finds
something new. To check right now, open **Actions > Health check > Run workflow** on GitHub, then reload the notebook.

### Looking after it for years

Nothing needs doing week to week. These are the only jobs, and each one is emailed to you in time:

| When | What to do |
|---|---|
| Once a year or so | [Make a new GitHub key](MORNING-KEY.md) |
| After about three years | The notebook's free space passes 75%. Delete the oldest PDFs there, or move to a bigger plan. Copies stay on your computer |
| When a warning names news sources | Replace them in `config/sources.yaml` |

Keep your monthly report emails: each one has that month's answers attached, as a backup.

### Your reports

They come to the same address as the paper: one after each week (Monday to Sunday) and one after each month. Each shows:

- how many stories you read, postponed and missed, and on which subjects
- how many days you were active
- the questions you answered and the to-dos you ticked
- a verdict, based mostly on the front page

| Verdict | When |
|---|---|
| You are keeping up | You read at least 60% of front-page stories and were active on at least 60% of days |
| You are partly keeping up | You read at least 30% of front-page stories, or were active on at least half the days |
| You are falling behind | Less than that |
| No reading marked | Nothing was marked or answered |

A story you open straight from the PDF or the email is not counted. Tap **Read** in the notebook for those.

### Share it, and keep your answers yours

Anyone can read every paper at the notebook's address, without a key or an account. What a visitor marks or writes stays on
their own device. Your saved answers open only with your key, which is inside the button in your email. So share the page's
address or the PDF, but do not forward the email.

## How it works

```mermaid
flowchart TD
  A[46 public sources] --> B[Collect]
  B --> C[Merge the same news]
  C --> D[Score and choose]
  D --> E[Lay out five pages]
  E --> F[Check the PDF]
  F --> G[Email]
  E --> H[(Notebook)]
  G --> I[You read, mark and answer]
  I --> H
  H --> J[Weekly and monthly reports]
```

1. **Start.** GitHub starts the job each morning, at about 06:00 in Dhaka. Five later tries do nothing if the paper is
   already made. No computer of yours has to be on.
2. **Collect.** It reads the public feeds of 46 labs, research archives and news sites. If one does not answer, the
   others still count.
3. **Merge.** Reports of the same event become one story that credits the other outlets. Stories already printed are
   left out.
4. **Score and choose.** Each story gets points for a reliable source, freshness, coverage by several outlets and its
   subject. Advertising and clickbait lose points. Then the subjects are balanced, so one topic cannot fill the paper.
5. **Lay out.** It picks the day's idea, study list, questions and coffee photo, and draws five A4 pages.
6. **Check.** The finished PDF is opened again to confirm its page count, page size and readable text.
7. **Deliver.** The paper is emailed, and its stories, questions and to-dos are added to the notebook.
8. **Report.** When a week or month has ended, the same job sends the report.

No AI model writes any of it. Summaries are the publishers' own opening sentences, and the choices, questions and
"why it matters" lines come from rules you can read and change. That keeps it free and predictable, but the questions
can feel general.

### Where things are kept

| What | Where |
|---|---|
| Code, settings and photos | The GitHub repository, which is public |
| Each day's PDF | Your email, and GitHub for 90 days (signed-in GitHub users can download it there) |
| Every PDF, to open on any day | Your Supabase project. Anyone can read them there. The notebook's **Past papers** opens them |
| Copies on your computer | The project's `papers` folder, if you switched that on. Named with number, date and headline |
| Marks and answers | A private Supabase database, opened only with your key |
| Passwords and the notebook key | GitHub's encrypted secrets |

## Make it yours

| To change | Edit |
|---|---|
| The news sources | `config/sources.yaml` |
| Ideas, study links, questions and email subject questions | `config/learning.yaml` |
| The front-page photos | Add a numbered `.jpg` to `assets/covers/` |
| The time it runs | `cron` in `.github/workflows/daily.yml` (in UTC) |

Commit and push, and the next paper uses the change.

## If something goes wrong

| Problem | What to do |
|---|---|
| An email says "today's paper was not sent" | It holds the error and a link to the run. Later tries follow by themselves until about 15:17 in Dhaka |
| No paper and no error email | Check spam. GitHub can start late or skip a start. A computer with the hourly download set up starts a missed paper itself. You can also use **Actions > Daily edition > Run workflow** |
| The paper comes late most days | The key for the 6:00 start may have expired. [Make a new one](MORNING-KEY.md) |
| The notebook says "No recent check" | The health check has not run for 13 hours or more. The key may have expired. [Make a new one](MORNING-KEY.md) |
| The papers have stopped | GitHub pauses schedules after 60 days without changes to the repository. The health check switches the job on again. To do it yourself, open **Actions > Daily edition** and enable it again |
| The run fails at sending | The Gmail App Password may have been removed. The error email cannot be sent then either, so look for GitHub's own email about a failed run. Make a new one and update the secret `AOC_SMTP_PASSWORD` |
| My answers are missing on a new device | Open the notebook once from the button in the email. That device then remembers you |
| The notebook cannot be reached | Check your connection, then check that the Supabase project is not paused |
| You need today's paper again | **Actions > Daily edition > Run workflow**, and tick the box to build again |
