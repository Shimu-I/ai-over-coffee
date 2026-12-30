# 0021 A private reading notebook, with weekly and monthly reports

- Status: accepted
- Date: 2026-12-30
- Decided by: you asked for answers and ticks to be saved as you type, and for reports on what you read or postponed

## Decision
- The PDF has form fields, but a PDF cannot send anything anywhere, so saving happens on a small web page.
- The page is an empty public shell on GitHub Pages. Editions, marks and answers are in a free Supabase database that can
  only be reached through four functions, each of which checks a private key. Only the key's SHA-256 is stored.
- The key is in the emailed link and in the browser's storage after the first visit. It is never in the PDF, because
  the PDFs of a public repository can be downloaded by others.
- Opening a story counts as reading it. "Keeping up" means at least 60% of front-page stories and active on 60% of days.
- Reports cover the last finished week (Monday to Sunday) and month, and are sent once, with the next daily run.

## Consequences
- Whoever has the link can read and change the notebook. Forwarding the email shares it.
- Stories opened straight from the PDF or email are not counted.
- If the notebook is down, the paper is still built and sent. Supabase pauses free projects that are not used for a
  week; the daily run counts as use.
