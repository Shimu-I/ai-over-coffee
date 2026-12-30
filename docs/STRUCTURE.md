# Folder structure

```
ai-over-coffee/
  config/            settings you may edit (patches never overwrite them)
    config.yaml        schedule, paths, collection and edition settings (all optional)
    sources.yaml       the list of news sources
    learning.yaml      concepts, study links, habits and brainstorming questions
  docs/              this documentation: numbered decisions and patch notes,
                     GUIDE.md, ARCHITECTURE.md, ENGINEERING-DECISIONS.md,
                     PROBLEMS-AND-SOLUTIONS.md, REPRODUCTION.md, plus living features.md,
                     ideas.md and roadmap.md
    decisions/
    patches/
  src/aoc/           the application, one subpackage per pipeline stage
    collectors/        fetch feeds
    processing/        clean text, deduplicate
    ranking/           score importance
    editorial/         choose stories, write the edition
    learning/          concepts, study list, to-do list, questions
    pdf/               fonts, page layout
    delivery/          email, reading reports
    monitoring/        health checks, doctor
  .github/workflows/  tests, the daily cloud edition, the notebook page and releases
  site/              the reading notebook's web page (GitHub Pages)
  notebook/          its database (Supabase): tables and access rules
  scripts/           small command-line tools (aoc, probe_sources.py, site_photos.py)
  tests/             unit tests (stdlib unittest)
  assets/covers/     the front-page photos, numbered, and photos.yaml that describes them
  data/              runtime state (SQLite database)        - git-ignored
  logs/              log files                              - git-ignored
  output/            generated PDFs                         - git-ignored
  .venv/             the project's Python environment       - git-ignored
  .env               secrets (email password)               - git-ignored
                     (or ~/.config/ai-over-coffee/env when the project drive cannot keep files private)
  .patch-backups/    copies of files a patch replaced       - git-ignored
  .patch-history/    local journal of every apply.sh run    - git-ignored
  PATCH_LEVEL        the number of the last applied patch   (committed)
  PATCH_LOG          one line per applied patch             (committed)
```

## Rules

1. **One pipeline stage, one subpackage.** New code goes in the stage it
   belongs to. If it fits nowhere, discuss it and record a decision first.
2. **Settings you edit live in `config/`.** Defaults live in code, so a missing
   key never breaks anything.
3. **Secrets live only in `.env`** (mode 600) and are never committed.
4. **Nothing in `data/`, `logs/` or `output/` is ever shipped by a patch.**
5. **Every change comes with a test**, and a patch is only kept if the whole
   test suite passes.
6. **Every patch adds a note to `docs/patches/`**, and every decision gets a
   numbered file in `docs/decisions/`.
