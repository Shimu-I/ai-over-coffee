# 0018 Every edition has exactly five pages, no games, and ends with questions

- Status: accepted (replaces 0012)
- Date: 2026-12-30
- Decided by: you asked for exactly five pages, no games, and brainstorming questions at the end

## Decision
- Page 1 front page, page 2 more stories and where the news came from, page 3 the idea of the day and
  five things to study, page 4 research, page 5 six brainstorming questions and ten to-dos.
- The word search, the quiz and `aoc quiz` are gone.
- Questions are chosen by the kind of story (open release, policy, compute and so on) from
  `config/learning.yaml` and printed next to the story they are about. No LLM writes them.
- Pages are fixed regions. Text is fitted to its region by type size first and shorter extracts second,
  so the page count cannot drift.
- If at least one story clears the front-page bar, the best runners-up fill the remaining front-page places.
  If none does, page 1 still says it is a quiet day.
- A feed's picture caption is never printed as a summary, and a publisher's own round-ups do not lead.

- Links instead of QR codes: the paper is read on a screen, so every story, paper and study item opens its
  original when tapped.

## Consequences
The layout only works with ReportLab's canvas, not its flowing documents, so a new page means designing one.
