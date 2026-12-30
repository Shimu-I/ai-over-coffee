"""Lay out the edition as an A4 newspaper with ReportLab (pure Python, fast, no system libraries)."""

from __future__ import annotations

from datetime import datetime, tzinfo
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, HRFlowable, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

from ..editorial.compose import Edition, Story
from ..processing.text import shorten
from .fonts import FontSet, sanitize

INK = colors.HexColor("#1b1b19")
CHARCOAL = colors.HexColor("#3b3b38")
MUTED = colors.HexColor("#6b685f")
ACCENT = colors.HexColor("#2f5d4b")
RULE = colors.HexColor("#bdb7a6")
PAPER = colors.HexColor("#fbf8f1")
PANEL = colors.HexColor("#f2ecdd")

PAGE_W, PAGE_H = A4
LM = 15 * mm
CW = PAGE_W - 2 * LM
BM = 17 * mm
TOP_FIRST = 47 * mm
TOP_INNER = 17 * mm
PAGES = 3


class Rotated180(Flowable):
    """Upside-down text, for answers you should not read by accident."""

    def __init__(self, inner: Flowable):
        super().__init__()
        self.inner = inner

    def wrap(self, aw, ah):
        self.w, self.h = self.inner.wrap(aw, ah)
        return self.w, self.h

    def draw(self):
        c = self.canv
        c.saveState()
        c.translate(self.w, self.h)
        c.rotate(180)
        self.inner.drawOn(c, 0, 0)
        c.restoreState()


class Renderer:
    def __init__(self, ed: Edition, fonts: FontSet, tz: tzinfo):
        self.ed, self.f, self.tz = ed, fonts, tz
        self.cov = fonts.coverage
        f = fonts
        mk = ParagraphStyle
        self.s = {
            "lead_h": mk("lead_h", fontName=f.serif_bold, fontSize=23, leading=26, textColor=INK, spaceAfter=3),
            "h2": mk("h2", fontName=f.serif_bold, fontSize=13, leading=15.5, textColor=INK, spaceAfter=2),
            "h3": mk("h3", fontName=f.serif_bold, fontSize=11, leading=13.2, textColor=INK, spaceAfter=1.5),
            "meta": mk("meta", fontName=f.sans_bold, fontSize=6.6, leading=8.6, textColor=ACCENT, spaceBefore=2, spaceAfter=3),
            "lead_body": mk("lead_body", fontName=f.serif, fontSize=10.2, leading=13.6, textColor=CHARCOAL, spaceAfter=3),
            "body": mk("body", fontName=f.serif, fontSize=8.9, leading=11.8, textColor=CHARCOAL, spaceAfter=2.5),
            "why": mk("why", fontName=f.serif_italic, fontSize=8.5, leading=11.2, textColor=CHARCOAL, spaceAfter=2),
            "label": mk("label", fontName=f.sans_bold, fontSize=7.6, leading=9, textColor=ACCENT),
            "caption": mk("caption", fontName=f.sans, fontSize=5.6, leading=6.8, textColor=MUTED, alignment=1),
            "small": mk("small", fontName=f.serif, fontSize=8.8, leading=11.4, textColor=CHARCOAL, spaceAfter=1.5),
            "tiny": mk("tiny", fontName=f.sans, fontSize=6.4, leading=8.2, textColor=MUTED),
            "link": mk("link", fontName=f.sans, fontSize=6.4, leading=8.2, textColor=ACCENT),
            "todo": mk("todo", fontName=f.serif, fontSize=9.4, leading=12, textColor=CHARCOAL),
            "concept_h": mk("concept_h", fontName=f.serif_bold, fontSize=19, leading=22, textColor=INK, spaceAfter=4),
            "quiet": mk("quiet", fontName=f.serif_italic, fontSize=10.5, leading=14, textColor=CHARCOAL),
            "grid": mk("grid", fontName=f.sans_bold, fontSize=10.5, leading=11, alignment=1, textColor=INK),
            "word": mk("word", fontName=f.sans_bold, fontSize=8.4, leading=11, textColor=INK),
        }

    # ---- text helpers ----------------------------------------------------------
    def t(self, text: str) -> str:
        return escape(sanitize(text or "", self.cov))

    def p(self, text: str, style: str) -> Paragraph:
        return Paragraph(self.t(text), self.s[style])

    def rich(self, markup: str, style: str) -> Paragraph:
        """Paragraph from markup we built ourselves (already escaped)."""
        return Paragraph(markup, self.s[style])

    def when(self, dt: datetime | None) -> str:
        return dt.astimezone(self.tz).strftime("%d %b, %H:%M") if dt else "date not given"

    def short_url(self, url: str) -> str:
        parts = urlsplit(url)
        host = parts.netloc[4:] if parts.netloc.startswith("www.") else parts.netloc
        return shorten(host + parts.path.rstrip("/"), 50)

    # ---- small building blocks ---------------------------------------------------
    def qr(self, url: str, size_mm: float, caption: str) -> Table:
        w = QrCodeWidget(url)
        w.barLevel = "M"
        x0, y0, x1, y1 = w.getBounds()
        size = size_mm * mm
        d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
        d.add(w)
        cell = Table([[d], [self.p(caption, "caption")]], colWidths=[max(size, 20 * mm)])
        cell.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                  ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                  ("BOTTOMPADDING", (0, 0), (0, 0), 2), ("BOTTOMPADDING", (0, 1), (0, 1), 0)]))
        return cell

    def section(self, title: str, note: str = "") -> list:
        head = f'<font name="{self.f.sans_bold}" size="8.4" color="#2f5d4b">{self.t(title.upper())}</font>'
        if note:
            head += f'  <font name="{self.f.sans}" size="6.8" color="#6b685f">{self.t(note)}</font>'
        return [Paragraph(head, self.s["label"]), Spacer(1, 1.5 * mm),
                HRFlowable(width="100%", thickness=0.7, color=INK, spaceAfter=3 * mm)]

    def meta_line(self, st: Story) -> Paragraph:
        bits = [st.source.upper(), self.when(st.published)]
        if st.also_covered_by:
            bits.append("ALSO: " + ", ".join(n.upper() for n in st.also_covered_by[:2]))
        return self.p("  ·  ".join(bits), "meta")

    def story_text(self, st: Story, lead: bool = False) -> list:
        out = [self.p(st.title, "lead_h" if lead else "h2"), self.meta_line(st)]
        if st.summary:
            out.append(self.p(st.summary, "lead_body" if lead else "body"))
        else:
            out.append(self.p("The source gave no summary. Scan the code to read the original.", "why"))
        label = f'<font name="{self.f.sans_bold}" size="6.4" color="#2f5d4b">WHY IT MATTERS  </font>'
        out.append(Paragraph(label + self.t(st.why), self.s["why"]))
        return out

    # ---- page 1 ----------------------------------------------------------------
    def page1(self) -> list:
        ed = self.ed
        out: list = []
        if ed.kind == "sample":
            banner = Table([[self.rich(
                f'<font name="{self.f.sans_bold}" color="#2f5d4b">SAMPLE EDITION</font>  Built from made-up test data, '
                "not real news. QR codes point to example.com. Learning content, puzzle and to-do list are real.", "tiny")]],
                colWidths=[CW])
            banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PANEL), ("BOX", (0, 0), (-1, -1), 0.5, ACCENT),
                                        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                                        ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
            out += [banner, Spacer(1, 3 * mm)]
        elif ed.kind == "preview":
            out += [self.p("PREVIEW. Built from real news but not counted as today's edition; its stories can appear again.", "tiny"),
                    Spacer(1, 2 * mm)]
        out += self.section("The Daily Headlines", "what happened, and why it matters")
        if ed.quiet:
            box = Table([[self.p("A quiet news day. Nothing from the last 48 hours cleared our bar for the front page, "
                                 "and we would rather print less than pad it. Page 2 has the research and today's lesson.",
                                 "quiet")]], colWidths=[CW])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PANEL), ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT),
                                     ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 12)]))
            return out + [box]

        lead = ed.headlines[0]
        lead_tbl = Table([[self.story_text(lead, True), self.qr(lead.url, 26, "Scan: original source")]],
                         colWidths=[CW - 34 * mm, 34 * mm])
        lead_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                      ("RIGHTPADDING", (0, 0), (0, 0), 6), ("RIGHTPADDING", (1, 0), (1, 0), 0),
                                      ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                                      ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE)]))
        out += [lead_tbl, Spacer(1, 4 * mm)]

        rest = ed.headlines[1:]
        if rest:
            col_w = (CW - 6 * mm) / 2
            qr_w = 21 * mm

            def cell(st: Story | None):
                if st is None:
                    return ""
                inner = Table([[self.story_text(st), self.qr(st.url, 15, "Scan: source")]],
                              colWidths=[col_w - qr_w - 2 * mm, qr_w])
                inner.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                           ("RIGHTPADDING", (0, 0), (0, 0), 5), ("RIGHTPADDING", (1, 0), (1, 0), 0),
                                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
                return inner

            rows = []
            for i in range(0, len(rest), 2):
                pair = rest[i:i + 2]
                rows.append([cell(pair[0]), "", cell(pair[1] if len(pair) > 1 else None)])
            grid = Table(rows, colWidths=[col_w, 6 * mm, col_w])
            style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                     ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                     ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LINEAFTER", (0, 0), (0, -1), 0.4, RULE)]
            for r in range(len(rows) - 1):
                style.append(("LINEBELOW", (0, r), (-1, r), 0.3, RULE))
                style.append(("TOPPADDING", (0, r + 1), (-1, r + 1), 7))
            grid.setStyle(TableStyle(style))
            out.append(grid)
        return out

    # ---- page 2 ----------------------------------------------------------------
    def page2(self) -> list:
        ed, c = self.ed, self.ed.concept
        out = self.section("Understanding AI", "one idea, explained simply")
        seen = (f"Seen today in: {ed.concept_seen_in}" if ed.concept_seen_in
                else "Not in today's headlines, but worth knowing.")
        lab = lambda s: f'<font name="{self.f.sans_bold}" size="6.6" color="#2f5d4b">{s}</font>'  # noqa: E731
        gap = Spacer(1, 2.2 * mm)
        body = [
            self.rich(lab("CONCEPT OF THE DAY"), "label"), Spacer(1, 1.5 * mm),
            self.p(c.name, "concept_h"),
            self.rich(lab("WHAT IT IS"), "label"), Spacer(1, 0.8 * mm), self.p(c.what, "lead_body"), gap,
            self.rich(lab("WHY IT IS INTERESTING"), "label"), Spacer(1, 0.8 * mm), self.p(c.interesting, "lead_body"), gap,
            self.rich(lab("WHAT YOU CAN LEARN"), "label"), Spacer(1, 0.8 * mm), self.p(c.task, "lead_body"), gap,
            self.p(seen, "tiny"),
        ]
        res = c.resources[0]
        panel = Table([[body, self.qr(res.url, 28, "Go deeper: " + shorten(res.title, 44))]],
                      colWidths=[CW - 42 * mm, 42 * mm])
        panel.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PANEL), ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 11),
                                   ("RIGHTPADDING", (0, 0), (0, 0), 8), ("RIGHTPADDING", (1, 0), (1, 0), 8),
                                   ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
        out += [panel, Spacer(1, 7 * mm)]

        out += self.section("Research Radar", "papers worth a look")
        if not ed.research:
            out.append(self.p("No research papers cleared the bar in the last 48 hours.", "quiet"))
        for i, st in enumerate(ed.research):
            text = [self.p(st.title, "h3"), self.meta_line(st)]
            if st.summary:
                text.append(self.p(st.summary, "body"))
            if i == 0:
                text.append(self.rich(f'<font name="{self.f.sans_bold}" size="6.4" color="#2f5d4b">WHY IT MATTERS  </font>'
                                      + self.t(st.why), "why"))
                row = Table([[text, self.qr(st.url, 20, "Scan: paper")]], colWidths=[CW - 28 * mm, 28 * mm])
                row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                         ("RIGHTPADDING", (0, 0), (0, 0), 6), ("RIGHTPADDING", (1, 0), (1, 0), 0),
                                         ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
                out.append(row)
            else:
                out += text + [self.p("Link: " + self.short_url(st.url), "link")]
            out.append(HRFlowable(width="100%", thickness=0.3, color=RULE, spaceBefore=2, spaceAfter=6))

        if ed.also:
            out += [Spacer(1, 3 * mm)] + self.section("Also on the Radar", "headlines that just missed the front page")
            for st in ed.also:
                out.append(self.rich(
                    f'<font name="{self.f.sans_bold}" size="6.4" color="#2f5d4b">{self.t(st.source.upper())}</font>  '
                    f'{self.t(st.title)}  <font name="{self.f.sans}" size="6.4" color="#6b685f">{self.t(self.short_url(st.url))}</font>',
                    "small"))
        out += [Spacer(1, 5 * mm), self.p(
            "How this paper is made: stories come from publishers' own feeds and are summarised by taking their opening "
            "sentences, never rewritten. 'Why it matters' lines are rule-based, not opinion. Always check the original.",
            "tiny")]
        return out

    # ---- page 3 ----------------------------------------------------------------
    def checkbox(self) -> Drawing:
        d = Drawing(4.2 * mm, 4.2 * mm)
        d.add(Rect(0.3, 0.3, 4.2 * mm - 0.6, 4.2 * mm - 0.6, strokeColor=INK, strokeWidth=0.8, fillColor=None))
        return d

    def puzzle_block(self, width: float) -> list:
        pz = self.ed.puzzle
        cell = width / pz.size
        data = [[Paragraph(self.t(ch), self.s["grid"]) for ch in row] for row in pz.grid]
        grid = Table(data, colWidths=[cell] * pz.size, rowHeights=[cell] * pz.size)
        grid.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                                  ("GRID", (0, 0), (-1, -1), 0.25, RULE), ("BOX", (0, 0), (-1, -1), 1, INK),
                                  ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        words = pz.words
        half = (len(words) + 1) // 2
        cols = [words[:half], words[half:]]
        rows = []
        for i in range(half):
            rows.append([self.p(cols[0][i], "word") if i < len(cols[0]) else "",
                         self.p(cols[1][i], "word") if i < len(cols[1]) else ""])
        wl = Table(rows, colWidths=[width / 2, width / 2])
        wl.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 1),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        key = Rotated180(self.p("Key: " + "; ".join(pz.key()), "tiny"))
        return [self.rich(f'<font name="{self.f.sans_bold}" size="7.4" color="#2f5d4b">WORD SEARCH</font>  '
                          f'<font name="{self.f.sans}" size="6.6" color="#6b685f">words run in any of six directions</font>', "label"),
                Spacer(1, 2 * mm), grid, Spacer(1, 2.5 * mm), wl, Spacer(1, 1.5 * mm), key]

    def quiz_block(self, width: float) -> Table:
        q = self.ed.quiz
        inner = [self.rich(f'<font name="{self.f.sans_bold}" size="7.4" color="#2f5d4b">QUICK QUIZ</font>', "label"),
                 Spacer(1, 1.5 * mm), self.p(q["q"], "small"), Spacer(1, 1.5 * mm),
                 Rotated180(self.p("Answer: " + q["a"], "tiny"))]
        box = Table([[inner]], colWidths=[width])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PANEL), ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
        return box

    def todo_block(self, width: float) -> list:
        rows = [[self.checkbox(), self.p(item, "todo")] for item in self.ed.todo]
        tbl = Table(rows, colWidths=[6.2 * mm, width - 6.2 * mm])
        tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                 ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 3.2),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2), ("LINEBELOW", (0, 0), (-1, -2), 0.25, RULE)]))
        return [self.rich(f'<font name="{self.f.sans_bold}" size="7.4" color="#2f5d4b">TODAY\'S 10</font>  '
                          f'<font name="{self.f.sans}" size="6.6" color="#6b685f">tick them off as you go</font>', "label"),
                Spacer(1, 2 * mm), tbl]

    def study_block(self, width: float) -> list:
        out = [self.rich(f'<font name="{self.f.sans_bold}" size="7.4" color="#2f5d4b">STUDY 5</font>  '
                         f'<font name="{self.f.sans}" size="6.6" color="#6b685f">from today\'s news</font>', "label"),
               Spacer(1, 2 * mm)]
        for i, c in enumerate(self.ed.study, 1):
            r = c.resources[0]
            text = [self.rich(f'<b>{i}. {self.t(c.name)}</b>', "small"), self.p(c.task, "small"),
                    self.p(f"{shorten(r.title, 46)}: {self.short_url(r.url)}", "link")]
            if i == 1:
                row = Table([[text, self.qr(r.url, 14, "Start here")]], colWidths=[width - 20 * mm, 20 * mm])
                row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                         ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                         ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
                out.append(row)
            else:
                out += text
            out.append(Spacer(1, 3.4 * mm))
        return out

    def page3(self) -> list:
        gap = 7 * mm
        lw = 88 * mm
        rw = CW - lw - gap
        out = self.section("Your Daily Brief", "puzzle, to-do list and study plan")
        left = self.puzzle_block(lw) + [Spacer(1, 5 * mm), self.quiz_block(lw)]
        right = self.todo_block(rw) + [Spacer(1, 5 * mm)] + self.study_block(rw)
        tbl = Table([[left, "", right]], colWidths=[lw, gap, rw])
        tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                 ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("LINEAFTER", (0, 0), (0, 0), 0.4, RULE)]))
        return out + [tbl]

    # ---- page furniture --------------------------------------------------------
    def date_label(self) -> str:
        return self.ed.day.strftime("%A, %d %B %Y")

    def draw_cup(self, c, x, y, s):
        c.saveState()
        c.setStrokeColor(ACCENT)
        c.setLineWidth(1.1)
        p = c.beginPath()
        p.moveTo(x, y + s * 0.55)
        p.lineTo(x + s * 0.8, y + s * 0.55)
        p.lineTo(x + s * 0.68, y + s * 0.12)
        p.curveTo(x + s * 0.66, y, x + s * 0.14, y, x + s * 0.12, y + s * 0.12)
        p.close()
        c.drawPath(p, stroke=1, fill=0)
        c.arc(x + s * 0.62, y + s * 0.2, x + s * 1.04, y + s * 0.5, startAng=-90, extent=180)
        for dx in (0.24, 0.4, 0.56):
            q = c.beginPath()
            q.moveTo(x + s * dx, y + s * 0.68)
            q.curveTo(x + s * (dx - 0.1), y + s * 0.8, x + s * (dx + 0.1), y + s * 0.9, x + s * dx, y + s * 1.04)
            c.drawPath(q, stroke=1, fill=0)
        c.restoreState()

    def on_first(self, c, doc):
        f, ed = self.f, self.ed
        c.saveState()
        c.setFillColor(PAPER)
        c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
        top = PAGE_H - 12 * mm
        c.setStrokeColor(INK)
        c.setLineWidth(1.6)
        c.line(LM, top, PAGE_W - LM, top)
        c.setFillColor(INK)
        c.setFont(f.serif_bold, 42)
        c.drawCentredString(PAGE_W / 2, PAGE_H - 27.5 * mm, sanitize(ed.publication, self.cov))
        self.draw_cup(c, LM + 2 * mm, PAGE_H - 30 * mm, 11 * mm)
        self.draw_cup(c, PAGE_W - LM - 15 * mm, PAGE_H - 30 * mm, 11 * mm)
        c.setFillColor(CHARCOAL)
        c.setFont(f.serif_italic, 10.5)
        c.drawCentredString(PAGE_W / 2, PAGE_H - 34.5 * mm, sanitize(ed.tagline, self.cov))
        c.setLineWidth(0.5)
        c.line(LM, PAGE_H - 37.5 * mm, PAGE_W - LM, PAGE_H - 37.5 * mm)
        c.setFont(f.sans_bold, 7.4)
        c.setFillColor(INK)
        c.drawString(LM, PAGE_H - 41.5 * mm, self.date_label().upper())
        c.setFillColor(ACCENT)
        c.drawCentredString(PAGE_W / 2, PAGE_H - 41.5 * mm, "AI & ML EDITION")
        c.setFillColor(INK)
        issue = {"real": f"ISSUE NO. {ed.issue_no}" if ed.issue_no else "", "preview": "PREVIEW", "sample": "SAMPLE ISSUE"}[ed.kind]
        c.drawRightString(PAGE_W - LM, PAGE_H - 41.5 * mm, issue)
        c.setLineWidth(1.6)
        c.line(LM, PAGE_H - 44 * mm, PAGE_W - LM, PAGE_H - 44 * mm)
        c.restoreState()

    def on_inner(self, c, doc):
        f = self.f
        c.saveState()
        c.setFillColor(PAPER)
        c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(f.serif_bold, 10)
        c.drawString(LM, PAGE_H - 11 * mm, sanitize(self.ed.publication, self.cov))
        c.setFont(f.sans, 7)
        c.setFillColor(MUTED)
        c.drawRightString(PAGE_W - LM, PAGE_H - 11 * mm, self.date_label())
        c.setStrokeColor(INK)
        c.setLineWidth(0.8)
        c.line(LM, PAGE_H - 13 * mm, PAGE_W - LM, PAGE_H - 13 * mm)
        c.restoreState()

    def draw_footer(self, c, total: int):
        f = self.f
        c.saveState()
        c.setStrokeColor(RULE)
        c.setLineWidth(0.5)
        c.line(LM, 12.5 * mm, PAGE_W - LM, 12.5 * mm)
        c.setFont(f.serif_italic, 7.2)
        c.setFillColor(MUTED)
        c.drawString(LM, 8.5 * mm, sanitize(self.ed.tagline, self.cov))
        c.setFont(f.sans, 7)
        c.drawRightString(PAGE_W - LM, 8.5 * mm, f"Page {c._pageNumber} of {total}")
        if self.ed.kind == "sample":
            c.setFillColor(ACCENT)
            c.setFont(f.sans_bold, 7)
            c.drawCentredString(PAGE_W / 2, 8.5 * mm, "SAMPLE EDITION - TEST DATA")
        c.restoreState()


def build_pdf(ed: Edition, path: Path, fonts: FontSet, tz: tzinfo) -> int:
    """Write the PDF and return its page count."""
    r = Renderer(ed, fonts, tz)
    info = {"pages": 0}

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._saved: list[dict] = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            info["pages"] = total
            for state in self._saved:
                self.__dict__.update(state)
                r.draw_footer(self, total)
                super().showPage()
            super().save()

    doc = BaseDocTemplate(
        str(path), pagesize=A4, leftMargin=LM, rightMargin=LM, topMargin=TOP_INNER, bottomMargin=BM,
        title=f"{ed.publication} - {r.date_label()}", author=ed.publication,
        subject="Daily AI and machine learning briefing", creator="AI Over Coffee",
    )
    first = PageTemplate(id="first", onPage=r.on_first, frames=[Frame(
        LM, BM, CW, PAGE_H - BM - TOP_FIRST, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="f1")])
    inner = PageTemplate(id="inner", onPage=r.on_inner, frames=[Frame(
        LM, BM, CW, PAGE_H - BM - TOP_INNER, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="f2")])
    doc.addPageTemplates([first, inner])
    story = r.page1() + [NextPageTemplate("inner"), PageBreak()] + r.page2() + [PageBreak()] + r.page3()
    doc.build(story, canvasmaker=NumberedCanvas)
    return info["pages"]
