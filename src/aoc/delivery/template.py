"""The HTML email: the front page in brief, in the same colours as the PDF. Inline styles and tables only,
no images and no tracking, because that is what mail programs render reliably."""

from __future__ import annotations

from html import escape
from typing import Any

from ..notebook import Report

SERIF = "Georgia,'Times New Roman',serif"
SANS = "Helvetica,Arial,sans-serif"


def _link(url: str) -> str:
    return escape(url, quote=True) if url.startswith(("https://", "http://")) else "#"


def _story(s: dict[str, Any], lead: bool) -> str:
    title, body, src = (("#ffffff", "#f3ede5", "#eca33d") if lead else ("#1f1613", "#3d322d", "#0b6660"))
    summary = (f'<p style="margin:8px 0 0;font:{17 if lead else 15}px/1.5 {SERIF};color:{body}">{escape(s["summary"])}</p>'
               if s.get("summary") else "")
    return (f'<p style="margin:0 0 6px;font:bold 12px {SANS};color:{src}">{escape(s["source"])}</p>'
            f'<a href="{_link(s["url"])}" style="font:bold {28 if lead else 19}px/1.2 {SERIF};color:{title};'
            f'text-decoration:none">{escape(s["title"])}</a>{summary}'
            f'<p style="margin:10px 0 0"><a href="{_link(s["url"])}" style="font:bold 14px {SANS};color:{src};'
            f'text-decoration:underline">Read the full story</a></p>')


def _button(url: str, text: str) -> str:
    return (f'<a href="{_link(url)}" style="display:inline-block;padding:13px 22px;background:#0b6660;border-radius:24px;'
            f'font:bold 15px {SANS};color:#ffffff;text-decoration:none">{escape(text)}</a>')


def html_body(digest: dict[str, Any], kind: str, publication: str, tagline: str, notebook: str = "") -> str:
    heads = digest.get("headlines") or []
    note = {"sample": "Sample edition: made-up test stories, not real news.",
            "preview": "Preview: real news, not counted as today's edition."}.get(kind, "")
    issue = f'Issue No. {digest["issue"]}' if digest.get("issue") else kind.capitalize() if kind != "real" else ""
    lead = _story(heads[0], True) if heads else (
        f'<p style="margin:0;font:bold 28px/1.2 {SERIF};color:#ffffff">A quiet news day.</p>'
        f'<p style="margin:8px 0 0;font:17px/1.5 {SERIF};color:#f3ede5">Nothing cleared the bar for the front page. '
        "The lesson and the questions are in the PDF.</p>")
    rows = "".join(f'<tr><td style="padding:20px 32px;border-top:1px solid #d9cfc5">{_story(s, False)}</td></tr>' for s in heads[1:5])
    concept, question = digest.get("concept") or {}, digest.get("question") or {}
    if concept:
        rows += (f'<tr><td style="padding:24px 32px;background:#eca33d"><p style="margin:0 0 6px;font:italic 15px {SERIF};color:#4a2c20">'
                 f'Today\'s idea</p><p style="margin:0;font:bold 24px/1.2 {SERIF};color:#2a1712">{escape(concept["name"])}</p>'
                 f'<p style="margin:8px 0 0;font:16px/1.5 {SERIF};color:#2a1712">{escape(concept["what"])}</p></td></tr>')
    if question:
        about = f'<p style="margin:8px 0 0;font:13px {SANS};color:#0b6660">{escape(question["about"])}</p>' if question.get("about") else ""
        rows += (f'<tr><td style="padding:24px 32px"><p style="margin:0 0 6px;font:italic 15px {SERIF};color:#75675f">To think over</p>'
                 f'<p style="margin:0;font:bold 19px/1.3 {SERIF};color:#1f1613">{escape(question["text"])}</p>{about}</td></tr>')
    if notebook:
        rows += (f'<tr><td style="padding:8px 32px 28px">{_button(notebook, "Mark stories and answer online")}'
                 f'<p style="margin:12px 0 0;font:13px/1.5 {SANS};color:#75675f">Your private notebook. This link opens it for anyone '
                 'who has it, so do not forward this email.</p></td></tr>')
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body style="margin:0;padding:0;background:#f3ede5">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3ede5"><tr><td align="center" style="padding:16px 8px">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px;background:#fdfcfa">'
        f'<tr><td style="padding:28px 32px 32px;background:#2a1712"><p style="margin:0;font:13px {SANS};color:#d9c3b2">'
        f'{escape(digest.get("date", ""))}{" &nbsp; " + escape(issue) if issue else ""}</p>'
        f'<p style="margin:6px 0 0;font:bold 42px/1.1 {SERIF};color:#ffffff">{escape(publication)}</p>'
        f'<p style="margin:4px 0 28px;font:italic 16px {SERIF};color:#d9c3b2">{escape(tagline)}</p>{lead}</td></tr>{rows}'
        f'<tr><td style="padding:20px 32px 28px;border-top:1px solid #d9cfc5;font:13px/1.5 {SANS};color:#75675f">'
        f'The full five-page edition is attached as a PDF. {escape(note)}</td></tr></table></td></tr></table></body></html>')


def report_html(r: Report, publication: str, notebook: str = "") -> str:
    """The weekly or monthly reading report."""
    head, facts = r.verdict
    td = "padding:20px 32px;border-top:1px solid #d9cfc5"
    p = f"margin:0 0 8px;font:16px/1.5 {SERIF};color:#3d322d"

    def bar(share: float, color: str = "#0b6660") -> str:
        full = max(0, min(100, round(share * 100)))
        cells = "".join(f'<td width="{w}%" style="height:12px;background:{c};font-size:0">&nbsp;</td>'
                        for w, c in ((full, color), (100 - full, "#e6ddd3")) if w)
        return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cells}</tr></table>'

    def section(title: str, body: str) -> str:
        return f'<tr><td style="{td}"><p style="margin:0 0 12px;font:bold 22px/1.2 {SERIF};color:#1f1613">{escape(title)}</p>{body}</td></tr>'

    def links(items: list[dict[str, Any]], limit: int) -> str:
        out = "".join(f'<p style="{p}"><a href="{_link(i["url"])}" style="color:#0b6660">{escape(i["title"])}</a> '
                      f'<span style="font:13px {SANS};color:#75675f">{escape(i.get("source", ""))}</span></p>' for i in items[:limit])
        more = len(items) - limit
        return out + (f'<p style="{p}">And {more} more.</p>' if more > 0 else "")

    def share(label: str, n: int, of: int) -> str:
        return (f'<tr><td style="padding:5px 12px 5px 0;font:14px {SANS};color:#3d322d">{escape(label)}</td>'
                f'<td width="45%" style="padding:5px 0">{bar(n / of if of else 0)}</td>'
                f'<td align="right" style="padding:5px 0 5px 12px;font:bold 14px {SANS};color:#1f1613;white-space:nowrap">{n} of {of}</td></tr>')
    table = '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
    rows = section("In numbers", table + share("Stories read", len(r.read), r.stories) + share("Postponed", len(r.postponed), r.stories)
                   + share("Not read", r.unread, r.stories) + share("Front page read", r.front_read, r.front)
                   + share("Days active", r.active_days, r.editions) + share("Questions answered", len(r.answers), r.questions)
                   + share("To-dos ticked", r.todos_done, r.todos) + "</table>")
    if r.topics:
        rows += section("What you read about", table + "".join(share(t, n, of) for t, n, of in r.topics) + "</table>")
    if r.postponed:
        rows += section("Still postponed", links(r.postponed, 12))
    if r.missed_front:
        rows += section("Front-page news you missed", links(r.missed_front, 10))
    if r.read:
        rows += section("What you read", links(r.read, 25))
    if r.answers:
        rows += section("What you wrote", "".join(
            f'<p style="margin:0 0 4px;font:bold 16px/1.4 {SERIF};color:#1f1613">{escape(q)}</p>'
            f'<p style="{p};margin-bottom:16px;white-space:pre-wrap">{escape(a[:600])}{"…" if len(a) > 600 else ""}</p>' for q, a in r.answers[:12]))
    if notebook:
        rows += f'<tr><td style="{td}">{_button(notebook, "Open my notebook")}</td></tr>'
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0;padding:0;background:#f3ede5">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3ede5"><tr><td align="center" style="padding:16px 8px">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px;background:#fdfcfa">'
        f'<tr><td style="padding:28px 32px 32px;background:#2a1712"><p style="margin:0;font:13px {SANS};color:#d9c3b2">{escape(publication)}: '
        f'your {r.name} in reading</p><p style="margin:6px 0 18px;font:bold 30px/1.15 {SERIF};color:#ffffff">{escape(r.span)}</p>'
        f'<p style="margin:0;font:bold 22px/1.25 {SERIF};color:#eca33d">{escape(head)}</p>'
        f'<p style="margin:8px 0 0;font:17px/1.5 {SERIF};color:#f3ede5">{escape(facts)}</p></td></tr>{rows}'
        f'<tr><td style="padding:20px 32px 28px;border-top:1px solid #d9cfc5;font:13px/1.5 {SANS};color:#75675f">'
        "Counted from what you marked or opened in your notebook. Stories opened straight from the PDF or this email are not seen, "
        "so mark those yourself.</td></tr></table></td></tr></table></body></html>")


def report_text(r: Report) -> str:
    head, facts = r.verdict
    lines = [f"Your {r.name} in reading: {r.span}", "", f"{head}. {facts}", "",
             f"Read {len(r.read)}, postponed {len(r.postponed)}, not read {r.unread} (of {r.stories} stories).",
             f"Questions answered: {len(r.answers)} of {r.questions}. To-dos ticked: {r.todos_done} of {r.todos}."]
    if r.postponed:
        lines += ["", "Still postponed:"] + [f"  - {i['title']}\n    {i['url']}" for i in r.postponed[:12]]
    return "\n".join(lines)
