"""Email the weekly and monthly reading reports when they fall due."""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Callable

from ..notebook import Notebook, NotebookError, Report, backup_csv, due_reports, make_report, mark_reported
from .mailer import MailSettings, build_plain_message, send_email
from .template import report_html, report_text


def send_report(cfg: dict[str, Any], nb: Notebook, r: Report, send_fn: Callable = send_email, backup: str = "") -> str | None:
    """Returns an error, or None when it was sent."""
    settings = MailSettings.from_env()
    if settings.missing():
        return "email is not set up"
    msg = build_plain_message(settings, f"{cfg['email']['subject_prefix']}: your {r.name} in reading: {r.span}", report_text(r))
    msg.add_alternative(report_html(r, cfg["publication"]["name"], nb.link(r.last.isoformat(), private=True)), subtype="html")
    if backup:
        msg.add_attachment(backup.encode("utf-8-sig"), maintype="text", subtype="csv", filename=f"My answers, {r.span}.csv")
    mail = cfg["email"]
    res = send_fn(settings, msg, retries=int(mail["retries"]), delays=tuple(float(d) for d in mail["retry_delays_seconds"]))
    return None if res.ok else res.error


def send_due_reports(conn: sqlite3.Connection, cfg: dict[str, Any], root: Path, today: date,
                     send_fn: Callable = send_email) -> list[str]:
    nb = Notebook.load(root)
    if not nb.ready:
        return []
    said = []
    for name, key, first, last in due_reports(conn, today):
        try:
            data = nb.call("nb_range", d1=first.isoformat(), d2=last.isoformat())
            r = make_report(name, first, last, data)
        except NotebookError as exc:
            said.append(f"{name}ly report: the notebook did not answer ({exc}); will try again tomorrow")
            continue
        if not r.editions:                       # the notebook did not exist yet
            continue
        error = send_report(cfg, nb, r, send_fn, backup_csv(data) if name == "month" and data.get("marks") else "")
        if error:
            said.append(f"{name}ly report not sent: {error}; will try again tomorrow")
        else:
            mark_reported(conn, key)
            said.append(f"{name}ly reading report sent ({r.span})")
    return said
