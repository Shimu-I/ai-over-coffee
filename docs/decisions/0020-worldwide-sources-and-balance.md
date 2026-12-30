# 0020 Worldwide sources, balanced subjects, and one story per event

- Status: accepted (extends 0013 and 0014)
- Date: 2026-12-30
- Decided by: you asked for AI, ML and deep learning from all over the world, above all computer vision, LLMs,
  agents, the big frontier companies and NVIDIA

## Decision
- 44 sources. `#ai` after a feed address keeps only the AI stories of a general news feed.
- A lab without a feed is read through its own sitemap (`sitemap.xml#/news/`): the title, description and date of at
  most ten recent pages. A page without its own date is ignored, because it may be old and only edited.
- Sources whose robots.txt says no are left out, such as The Register and Google News. Meta comes from its newsroom,
  because its AI blog forbids automated reading.
- Stories that share the day's rare words are one event. The best telling is printed, the others are credited, and
  coverage by several outlets lifts it.
- A paper each on vision, LLMs, agents and machine learning comes first; the rest are chosen by score. Page 2 keeps a
  place for NVIDIA, a frontier lab, the world outside the US, vision and agents when there is such a story.

## Consequences
- About twice as many articles a day, so titles are only compared when they share a word.
- Matching events by words can now and then join two different stories, or miss a pair.
