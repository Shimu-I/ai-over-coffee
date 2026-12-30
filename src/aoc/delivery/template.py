"""The HTML email: the front page in brief, in the same colours as the PDF. Inline styles and tables only,
no images and no tracking, because that is what mail programs render reliably."""

from __future__ import annotations

from html import escape
from typing import Any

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


def html_body(digest: dict[str, Any], kind: str, publication: str, tagline: str) -> str:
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
