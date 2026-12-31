"""The HTML email: the front page in brief, in the same colours as the PDF. Tables and inline styles, because that is
what mail programs render reliably. The one picture travels inside the email, so nothing is loaded or tracked."""

from __future__ import annotations

from html import escape
from typing import Any

from ..notebook import Report

SERIF = "Georgia,'Times New Roman',serif"
SANS = "Helvetica,Arial,sans-serif"
ESPRESSO, CREMA, TEAL, CREAM, PAPER, INK = "#2a1712", "#eca33d", "#0b6660", "#f3ede5", "#fdfcfa", "#1f1613"


def _link(url: str) -> str:
    return escape(url, quote=True) if url.startswith(("https://", "http://")) else "#"


def _button(url: str, text: str, back: str = TEAL, fore: str = "#ffffff") -> str:
    return (f'<a href="{_link(url)}" style="display:inline-block;padding:13px 24px;background:{back};border-radius:26px;'
            f'font:bold 15px {SANS};color:{fore};text-decoration:none">{escape(text)}</a>')


def _page(rows: str, preview: str = "") -> str:
    """The frame every email shares. `preview` is the line an inbox shows after the subject."""
    hidden = f'<div style="display:none;max-height:0;overflow:hidden">{escape(preview)}{"&#8203; " * 60}</div>' if preview else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light only">'
        "<style>@media(max-width:480px){.p{padding-left:20px!important;padding-right:20px!important}.h{font-size:26px!important}}</style></head>"
        f'<body style="margin:0;padding:0;background:{CREAM}">{hidden}'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{CREAM}"><tr>'
        '<td align="center" style="padding:20px 8px 32px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="max-width:620px;background:{PAPER};border-radius:20px;overflow:hidden">{rows}</table></td></tr></table></body></html>')


def _card(inner: str, back: str, pad: str = "10px 20px") -> str:
    return (f'<tr><td class="p" style="padding:{pad}"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td style="padding:26px 28px;background:{back};border-radius:16px">{inner}</td></tr></table></td></tr>')


def _by(s: dict[str, Any], topics: dict[str, str], strong: str, soft: str) -> str:
    topic = topics.get(s["url"], "")
    return (f'<p style="margin:0 0 8px;font:13px {SANS};color:{soft}"><b style="color:{strong}">{escape(s["source"])}</b>'
            f'{"&ensp;" + escape(topic) if topic else ""}</p>')


def _lead(s: dict[str, Any], topics: dict[str, str]) -> str:
    summary = f'<p style="margin:12px 0 0;font:17px/1.55 {SERIF};color:#f3ede5">{escape(s["summary"])}</p>' if s.get("summary") else ""
    return (_by(s, topics, CREMA, "#d9c3b2")
            + f'<a class="h" href="{_link(s["url"])}" style="font:bold 32px/1.18 {SERIF};color:#ffffff;text-decoration:none">{escape(s["title"])}</a>'
            f'{summary}<p style="margin:22px 0 0">{_button(s["url"], "Read the full story", CREMA, ESPRESSO)}</p>')


def _story(s: dict[str, Any], topics: dict[str, str], last: bool) -> str:
    summary = f'<p style="margin:8px 0 0;font:15px/1.5 {SERIF};color:#4a3d37">{escape(s["summary"])}</p>' if s.get("summary") else ""
    line = "" if last else "border-bottom:1px solid #e6ddd3"
    return (f'<tr><td class="p" style="padding:0 32px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td style="padding:22px 0;{line}">{_by(s, topics, TEAL, "#75675f")}'
            f'<a href="{_link(s["url"])}" style="font:bold 20px/1.25 {SERIF};color:{INK};text-decoration:none">{escape(s["title"])}</a>{summary}'
            f'<p style="margin:10px 0 0"><a href="{_link(s["url"])}" style="font:bold 14px {SANS};color:{TEAL};text-decoration:none">'
            "Read it&nbsp;&rarr;</a></p></td></tr></table></td></tr>")


def _inside(digest: dict[str, Any]) -> str:
    """What is in the attached PDF, in numbers."""
    c = digest.get("counts") or {}
    parts = [(len(digest.get("headlines") or []) + c.get("also", 0), "stories"), (c.get("research", 0), "new papers"),
             (c.get("questions", 0), "questions")]
    cells = "".join(f'<td align="center" width="33%" style="font:13px {SANS};color:#75675f"><span style="font:bold 30px/1.2 {SERIF};color:{INK}">'
                    f"{n}</span><br>{name}</td>" for n, name in parts if n)
    table = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cells}</tr></table>' if cells else ""
    return (f'{table}<p style="margin:{16 if table else 0}px 0 0;font:15px/1.5 {SERIF};color:#4a3d37;text-align:center">'
            "The full five-page edition is attached as a PDF.</p>")


def html_body(digest: dict[str, Any], kind: str, publication: str, tagline: str, notebook: str = "", photo: str = "",
              reminders: list[dict[str, str]] | None = None) -> str:
    """`photo` is the address of the banner, which already has the paper's name on it."""
    heads = digest.get("headlines") or []
    topics = {i["url"]: i.get("topic", "") for i in digest.get("items") or [] if i.get("url")}
    note = {"sample": "Sample edition: made-up test stories, not real news.",
            "preview": "Preview: real news, not counted as today's edition."}.get(kind, "")
    issue = digest.get("serial") or (kind.capitalize() if kind != "real" else "")
    dark = f"background:{ESPRESSO}"
    badge = (f'<span style="display:inline-block;margin-right:12px;padding:6px 14px;background:{CREMA};border-radius:16px;font:bold 15px {SANS};'
             f'color:{ESPRESSO};white-space:nowrap">{escape(issue)}</span>') if issue else ""
    rows = (f'<tr><td class="p" style="padding:18px 32px;{dark};border-radius:20px 20px 0 0;font:15px {SANS};color:#f3ede5">'
            f'{badge}{escape(digest.get("date", ""))}</td></tr>')
    for r in reminders or []:
        rows += (f'<tr><td class="p" style="padding:24px 32px 26px;background:{CREMA}"><p style="margin:0 0 6px;font:bold 22px/1.25 {SERIF};color:{ESPRESSO}">Reminder</p>'
                 f'<p style="margin:0;font:17px/1.5 {SERIF};color:{ESPRESSO}">{escape(r["text"])}</p>'
                 + (f'<p style="margin:16px 0 0">{_button(r["link"], r["button"], ESPRESSO, "#ffffff")}</p>' if r["link"] else "") + "</td></tr>")
    if photo:
        rows += (f'<tr><td style="{dark};font-size:0;line-height:0"><img src="{escape(photo, quote=True)}" width="620" alt="{escape(publication, quote=True)}" '
                 f'style="display:block;width:100%;height:auto;border:0;font:bold 42px/1.4 {SERIF};color:#ffffff"></td></tr>')
    else:
        rows += (f'<tr><td class="p" style="padding:6px 32px 28px;{dark}"><p style="margin:0;font:bold 46px/1.1 {SERIF};color:#ffffff">{escape(publication)}</p>'
                 f'<p style="margin:6px 0 0;font:italic 17px {SERIF};color:#d9c3b2">{escape(tagline)}</p></td></tr>')
    lead = _lead(heads[0], topics) if heads else (
        f'<p class="h" style="margin:0;font:bold 32px/1.18 {SERIF};color:#ffffff">A quiet news day.</p>'
        f'<p style="margin:12px 0 0;font:17px/1.55 {SERIF};color:#f3ede5">Nothing cleared the bar for the front page. '
        "The lesson and the questions are in the PDF.</p>")
    rows += f'<tr><td class="p" style="padding:4px 32px 36px;{dark}">{lead}</td></tr>'
    more = heads[1:5]
    if more:
        rows += (f'<tr><td class="p" style="padding:30px 32px 0;font:bold 26px/1.2 {SERIF};color:{INK}">Also today</td></tr>'
                 + "".join(_story(s, topics, s is more[-1]) for s in more))
    concept, question = digest.get("concept") or {}, digest.get("question") or {}
    if concept:
        rows += _card(f'<p style="margin:0 0 6px;font:italic 15px {SERIF};color:#4a2c20">Today\'s idea</p>'
                      f'<p style="margin:0;font:bold 25px/1.2 {SERIF};color:{ESPRESSO}">{escape(concept["name"])}</p>'
                      f'<p style="margin:10px 0 0;font:16px/1.55 {SERIF};color:{ESPRESSO}">{escape(concept["what"])}</p>', CREMA, "14px 20px 8px")
    if question or notebook:
        ask = (f'<p style="margin:0 0 6px;font:italic 15px {SERIF};color:#cfe6e2">To think over</p>'
               f'<p style="margin:0;font:bold 22px/1.3 {SERIF};color:#ffffff">{escape(question["text"])}</p>'
               + (f'<p style="margin:8px 0 0;font:13px/1.45 {SANS};color:#cfe6e2">{escape(question["about"])}</p>' if question.get("about") else "")
               ) if question else ""
        if notebook:
            ask += (f'<p style="margin:{22 if question else 0}px 0 0">{_button(notebook, "Mark stories and answer online", "#ffffff", TEAL)}</p>'
                    f'<p style="margin:14px 0 0;font:13px/1.5 {SANS};color:#cfe6e2">This button lets you change your saved answers, '
                    f'so do not forward this email. To share the paper, share {escape(notebook.split("#")[0])}</p>')
        rows += _card(ask, TEAL, "8px 20px")
    rows += _card(_inside(digest), CREAM, "8px 20px 20px")
    if note:
        rows += f'<tr><td class="p" align="center" style="padding:0 32px 24px;font:13px/1.5 {SANS};color:#75675f">{escape(note)}</td></tr>'
    return _page(rows, heads[0].get("summary", "") if heads else "")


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
    top = (f'<tr><td class="p" style="padding:30px 32px 34px;background:{ESPRESSO};border-radius:20px 20px 0 0"><p style="margin:0;font:13px {SANS};color:#d9c3b2">'
           f'{escape(publication)}: your {r.name} in reading</p><p style="margin:6px 0 18px;font:bold 32px/1.15 {SERIF};color:#ffffff">{escape(r.span)}</p>'
           f'<p style="margin:0;font:bold 22px/1.25 {SERIF};color:{CREMA}">{escape(head)}</p>'
           f'<p style="margin:8px 0 0;font:17px/1.5 {SERIF};color:#f3ede5">{escape(facts)}</p></td></tr>')
    end = (f'<tr><td class="p" style="padding:20px 32px 28px;border-top:1px solid #d9cfc5;font:13px/1.5 {SANS};color:#75675f">'
           "Counted from what you marked or opened in your notebook. Stories opened straight from the PDF or this email are not seen, "
           "so mark those yourself.</td></tr>")
    return _page(top + rows + end, f"{head}. {facts}")


def report_text(r: Report) -> str:
    head, facts = r.verdict
    lines = [f"Your {r.name} in reading: {r.span}", "", f"{head}. {facts}", "",
             f"Read {len(r.read)}, postponed {len(r.postponed)}, not read {r.unread} (of {r.stories} stories).",
             f"Questions answered: {len(r.answers)} of {r.questions}. To-dos ticked: {r.todos_done} of {r.todos}."]
    if r.postponed:
        lines += ["", "Still postponed:"] + [f"  - {i['title']}\n    {i['url']}" for i in r.postponed[:12]]
    return "\n".join(lines)
