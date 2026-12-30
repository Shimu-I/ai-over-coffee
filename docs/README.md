# AI Over Coffee - documentation

Everything here is numbered so the story reads in order.

| Folder / file | What it holds |
|---|---|
| [STRUCTURE.md](STRUCTURE.md) | The folder layout and the rules for where things go |
| [decisions/](decisions/) | One short file per decision we took, numbered `NNNN-slug.md` |
| [patches/](patches/) | One file per patch, numbered `NNN-slug.md`: what changed, how it was tested |
| [roadmap.md](roadmap.md) | What is planned next (a plan, not a promise) |

## Conventions

- Decision files are numbered from `0001` with no gaps. Never rewrite history:
  if a decision changes, add a new file and mark the old one `Superseded by`.
- Every patch ships its own note in `patches/` and any new decisions in
  `decisions/`. A test checks the numbering stays consecutive.
- Dates are `YYYY-MM-DD`.

## Decisions

- [0001 Project identity and goals](decisions/0001-project-identity-and-goals.md)
- [0002 Stack and constraints](decisions/0002-stack-and-constraints.md)
- [0003 Updates arrive as numbered patch zips](decisions/0003-updates-as-numbered-patch-zips.md)
- [0004 Sources are candidates until probed](decisions/0004-sources-are-candidates-until-probed.md)
- [0005 Folder structure and docs convention](decisions/0005-folder-structure-and-docs.md)
- [0006 The apply script cleans up and keeps a local journal](decisions/0006-apply-script-cleanup-and-journal.md)
- [0007 The apply script finds the project, can delete, can push, and keeps a ledger](decisions/0007-applier-detects-project-deletes-and-keeps-a-ledger.md)
- [0008 GitHub Actions runs the tests only](decisions/0008-github-actions-runs-tests-only.md)

## Patches

- [001 Project skeleton, config, SQLite schema and source probe](patches/001-project-skeleton.md)
- [002 Folder rules, docs folder and a smarter apply script](patches/002-structure-docs-applier.md)
