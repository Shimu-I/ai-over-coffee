# Features

What AI Over Coffee does today. A living document, updated with every patch that adds or
changes something you can see. Ideas for later are in [ideas.md](ideas.md).

## The paper
Exactly five A4 pages, every day, each paper with its own number (No. 1, No. 2 and so on) beside the date:
1. **Front page**: a different coffee photo each day, the lead and up to four more stories, each with a link to the original.
2. **More stories**, and a chart of where the day's articles came from.
3. **Understanding AI**: one idea explained simply, and five things to study with links.
4. **Research radar**: up to five papers in the authors' own words.
5. **Think it over**: six brainstorming questions about that day's stories with boxes to type in, and ten to-dos to tick.

A quiet news day says so instead of padding. Tap any story, paper or study item to open the original.

## Choosing and trusting
- 46 public sources from around the world: labs and companies (OpenAI, Anthropic, Google, Meta, xAI, DeepSeek,
  Mistral, NVIDIA and more), arXiv (AI, learning, language, vision, agents, robotics), and press from the US,
  Europe, China, Korea, India and Africa.
- A lab without a feed is read through its own public sitemap: title, description and date of recent pages only.
- The same news told by several outlets becomes one story that credits the others and ranks higher.
- Every day there is one: a paper each on computer vision, LLMs, agents and machine learning, and news on NVIDIA,
  a frontier lab, and the world outside the US.
- Scored by source reliability, freshness, multi-outlet coverage and topic; promotional,
  clickbait and speculative items are penalised.
- A printed story never appears again, nor do follow-ups to it.
- Nothing is rewritten; every story links to its source.

## Delivery
- The subject line is the paper's name, the day's lead story and a question about it.
- The email opens with the same photo as that day's front page. It travels inside the email, so opening it is not tracked.
- Emailed as a designed message with the PDF attached, through Gmail (App Password), retried on temporary failures, never sent
  twice. Secrets live in a private file, never in the project.

## Reading notebook and reports (optional)
Switched on with the steps in [REPRODUCTION.md](REPRODUCTION.md), part 4.
- A page for each edition that anyone can read, with your photos and a cup that fills as you read: one bean per story, and latte art
  when all are read. It is skipped on devices that cannot show it or ask for less motion.
- On that page, mark stories read or postponed, answer the questions, tick the to-dos. It saves as you type,
  keeps unsent changes on the device when there is no connection, and lists what you postponed in the last 30 days.
- A report by email after each week and month: read, postponed and missed stories, by subject, and whether you are keeping up.
  `scripts/aoc report` shows the last 7 days; `--month` this month; `--send` emails it.

- Every past paper, by month. **Open this day** brings back that day's stories and answers, and **PDF** opens the paper itself.
- **AI, year by year**, under **Worth reading**: a column of years, from the latest at the top back to 2000. Each year lists its breakthroughs, new models
  and big news, each with a link, from [site/timeline.json](../site/timeline.json). New models and news that four newsrooms told
  are added by themselves from each day's paper.
- **Picked for today**, on the page only: each day four strong stories from recent weeks that were not in the paper,
  and one landmark from [config/landmarks.yaml](../config/landmarks.yaml). They do not count in your totals or reports.
- Four parts, one tap apart in the menu at the top: **Today**, **Worth reading**, **My progress** and **Past papers**. Buttons
  below the header go to each section of the part you are in.
- **Month by month**: stories read, active days, answers and to-dos for every month and year since the first paper.
- A read-only dashboard on that page: days active, days in a row, totals, and a calendar where each day's cup fills with the
  share of stories you read. It updates as you mark, type and tick.

## Running by itself
Choose one:
- **Error email**: if a paper cannot be made or sent, you get the error by email, once at the first failure and again if
  the day's last try fails. A paper that was built but not sent is tried again.
- **Health check**: at 06:45, 09:45, 12:45, 15:45 and 21:45 it checks that today's paper was sent, that the daily job is
  switched on, that the 6:00 start works, and that the notebook answers. The notebook shows the result and the last 14
  days. A problem is emailed once a day (needs the notebook and the Supabase start).
- **Early warnings**, once a week: the GitHub key ends within 20 days, the notebook's space is three quarters full, or a
  quarter of the news sources have stopped working.
- **A backup of your answers**: the monthly report has them attached as a table.
- **Reminders**: notes you set for certain days appear at the top of that morning's email (`reminders` in the settings).
- **Missed starts**: if GitHub never starts the job, Supabase can start it at 06:00 (optional), and so does a computer
  with the hourly download set up.
- **Cloud** (free, no computer needed): GitHub builds the paper each morning. `scripts/aoc schedule install --cloud`
  makes this machine download new PDFs to the project's `papers` folder whenever it is on and online. A file is named like
  `No. 3, 1 January 2027, Main headline.pdf`.
- **Local**: `scripts/aoc schedule install` switches on hourly collection, the 06:30 edition (Asia/Dhaka)
  and a health check at 08:00. Runs missed while the laptop was off happen as soon as it is back.
- A missed morning edition is built and sent by the next hourly run, up to 14 hours late.
- Alert emails only for real problems, at most once a day for the same problem.
- Logs rotate; old PDFs, articles and logs are cleaned up automatically.

## Commands (try `scripts/aoc --help`)
`doctor` `setup` `sample` `preview` `collect` `edition` `brew` `retry` `check-links`
`daily` `tick` `health` `housekeeping` `sync` `report` `schedule` `patches` `status`

## Check the schedule yourself
1. `scripts/aoc schedule install`, then `scripts/aoc schedule status`: three timers, next run 06:30.
2. `loginctl enable-linger $USER` so it runs while you are logged out.
3. `scripts/aoc daily` once by hand: the whole morning job, the same one the timer runs.
4. Missed-run test: shut down before 06:30 and start after. `journalctl --user -u aoc-daily -u aoc-tick`
   should show a run shortly after boot, and the email should arrive.
5. Reboot test: reboot, then `scripts/aoc schedule status` should still show all three timers active.

## Not yet
A weekly edition, interest filters and a local-LLM option. See
[roadmap.md](roadmap.md) and [ideas.md](ideas.md).
