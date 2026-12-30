# Features

What AI Over Coffee does today. A living document, updated with every patch that adds or
changes something you can see. Ideas for later are in [ideas.md](ideas.md).

## The paper
- Three A4 pages, ivory paper, serif masthead, forest-green accents, print-ready.
- Page 1: three to five headlines with the publisher's own opening sentences, a "why it matters"
  line and a QR code to the original.
- Page 2: one concept of the day explained in plain English with a study link, a research radar
  and the stories that just missed the front page.
- Page 3: a word search built from that day's headlines, a quick quiz, ten to-dos and five things
  to study with links.
- A quiet news day says so instead of padding.

## Choosing and trusting
- About twenty public feeds (company blogs, arXiv, industry press); sources without a feed are
  reported, never scraped.
- Near-identical stories merge into one that credits the other outlets.
- Scored by source reliability, freshness, multi-outlet coverage and topic; promotional,
  clickbait and speculative items are penalised.
- A printed story never appears again, nor do follow-ups to it.
- Nothing is rewritten; every story links to its source.

## Delivery
- Emailed as a PDF attachment through Gmail (App Password), retried on temporary failures, never sent
  twice. Secrets live in a private file, never in the project.

## Running by itself
- `scripts/aoc schedule install` switches on: hourly collection, the 06:30 edition (Asia/Dhaka),
  and a health check at 08:00. Runs missed while the laptop was off or asleep happen as soon as it is back.
- A missed morning edition is built and sent by the next hourly run, up to 14 hours late.
- Alert emails only for real problems, at most once a day for the same problem.
- Logs rotate; old PDFs, articles and logs are cleaned up automatically.

## Commands (try `scripts/aoc --help`)
`doctor` `setup` `sample` `preview` `collect` `edition` `brew` `retry` `quiz` `check-links`
`daily` `tick` `health` `housekeeping` `schedule` `patches` `status`

## Check the schedule yourself
1. `scripts/aoc schedule install`, then `scripts/aoc schedule status`: three timers, next run 06:30.
2. `loginctl enable-linger $USER` so it runs while you are logged out.
3. `scripts/aoc daily` once by hand: the whole morning job, the same one the timer runs.
4. Missed-run test: shut down before 06:30 and start after. `journalctl --user -u aoc-daily -u aoc-tick`
   should show a run shortly after boot, and the email should arrive.
5. Reboot test: reboot, then `scripts/aoc schedule status` should still show all three timers active.

## Not yet
Smarter research picks, a weekly edition, interest filters and a local-LLM option. See
[roadmap.md](roadmap.md) and [ideas.md](ideas.md).
