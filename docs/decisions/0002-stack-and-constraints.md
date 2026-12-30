# 0002 Stack and constraints

- Status: accepted
- Date: 2026-11-24
- Decided by: you (constraints), assistant (choices within them)

## Context
Ubuntu 24.04 laptop, Ryzen 5, 16 GB RAM, limited disk, no NVIDIA GPU, no paid
APIs. It should run quietly in the background.

## Decision
- Python 3.12 in a **project virtual environment** (`.venv`); nothing is
  installed system-wide by the project.
- SQLite for all persistent state.
- systemd user timers for scheduling (arrives in a later patch).
- RSS and other free public sources only. No paid APIs or subscriptions.
- No always-on LLM. Summaries are deterministic and rule-based; an optional
  local model can be added later if the hardware allows.
- Keep dependencies few and lightweight.

## Consequences
Everything works offline-first and costs nothing. Summaries read less smoothly
than an LLM's, which we accept and keep honest by quoting source text.
