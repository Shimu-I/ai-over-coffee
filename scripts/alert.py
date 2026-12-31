#!/usr/bin/env python3
"""Email the error when the daily cloud run fails (.github/workflows/daily.yml calls this).

Uses only Python itself, so it still works when installing the libraries is what failed.
Usage: python scripts/alert.py LOG_FILE [--last] [--test]
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from aoc.delivery.mailer import MailSettings, build_plain_message, send_email  # noqa: E402

LINES = 40
SECRETS = ("AOC_SMTP_PASSWORD", "AOC_NOTES_KEY")


def compose(log: str, env: Mapping[str, str], last: bool = False, test: bool = False) -> tuple[str, str]:
    for name in SECRETS:                       # the log should never hold these, but an email must not risk it
        for value in {env.get(name, ""), env.get(name, "").replace(" ", "")}:
            if len(value) >= 6:
                log = log.replace(value, "[hidden]")
    lines = [line.rstrip() for line in log.splitlines() if line.strip()]
    errors = [line for line in lines if "error" in line.lower() or "could not" in line.lower() or "failed" in line.lower()]
    if test:
        subject, first = "AI Over Coffee: TEST of the error email", "This is only a test. Nothing is wrong with your paper."
    else:
        subject, first = "AI Over Coffee: today's paper was not sent", "Today's paper could not be made or sent."
    next_step = ("That was the last automatic try today. You can start it yourself: open the link below, "
                 "go to Daily edition and press Run workflow." if last else
                 "It is tried again several times until about 15:17 Dhaka time. If a later try works, the paper arrives as usual.")
    body = [first, next_step, "", "THE ERROR", errors[-1] if errors else "The run stopped before the paper was started. The link shows which step.",
            "", "Full details of the run:", env.get("RUN_URL", "")]
    if lines:
        body += ["", f"LAST LINES OF THE LOG (up to {LINES})", *lines[-LINES:]]
    return subject, "\n".join(body) + "\n"


def main(argv: list[str], env: Mapping[str, str] | None = None, send=send_email) -> int:
    env = os.environ if env is None else env
    path = Path(argv[0])
    log = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    settings = MailSettings.from_env(env)
    if settings.missing():
        print("No error email: email is not set up.")
        return 0
    res = send(settings, build_plain_message(settings, *compose(log, env, "--last" in argv, "--test" in argv)))
    print("Error email sent." if res.ok else f"The error email could not be sent: {res.error}")
    return 0 if res.ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
