"""Lay out the edition as exactly five A4 pages with ReportLab.

Every page is a set of fixed regions. Text is fitted to its region by trying type sizes from large to
small, so pages stay full on thin days, never spill on busy ones, and the page count cannot change.
When even the smallest size does not fit, LayoutError asks the pipeline to try again with less text.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Callable, Sequence
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, Spacer

from ..editorial.compose import TOPIC_NAMES, Edition, Story
from ..processing.text import extractive_summary, shorten
from .covers import Cover, band_image
from .fonts import FontSet, sanitize

ESPRESSO = HexColor("#2a1712")
ROAST = HexColor("#4a2c20")
CREMA = HexColor("#eca33d")
MILK = HexColor("#f3ede5")
PAPER = HexColor("#fdfcfa")
INK = HexColor("#1f1613")
BODY = HexColor("#3d322d")
MUTED = HexColor("#75675f")
RULE = HexColor("#d9cfc5")
TEAL = HexColor("#0b6660")
WHITE = HexColor("#ffffff")

PAGES = 5
W, H = A4
M = 40.0                 # side margin
CW = W - 2 * M
FOOT = 46.0              # content never goes below this
GAP = 22.0

Build = Callable[[float], list[Flowable]]


class LayoutError(Exception):
    """The text does not fit its region even at the smallest type size."""


def measure(flow: Sequence[Flowable], width: float) -> float:
    return sum(f.wrap(width, 10_000)[1] for f in flow)


class Renderer:
    def __init__(self, ed: Edition, fonts: FontSet, tz: tzinfo, canvas: Canvas):
        self.ed, self.f, self.tz, self.c = ed, fonts, tz, canvas
        self.cov = fonts.coverage

    # ---- text ------------------------------------------------------------------
    def clean(self, text: str) -> str:
        return sanitize(text or "", self.cov)

    def para(self, text: str, size: float, *, font: str = "", color: Color = BODY, lead: float = 1.36,
             align: int = 0, markup: bool = False) -> Paragraph:
        style = ParagraphStyle("p", fontName=font or self.f.serif, fontSize=size, leading=size * lead,
                               textColor=color, alignment=align)
        return Paragraph(text if markup else escape(self.clean(text)), style)

    def head(self, text: str, size: float, color: Color = INK) -> Paragraph:
        return self.para(text, size, font=self.f.serif_bold, color=color, lead=1.12)

    def meta(self, st: Story, size: float, name: Color = TEAL, rest: Color = MUTED) -> Paragraph:
        bits = [self.when(st.published)]
        if st.topic and (st.kind == "research" or st.topic != "ml"):
            bits.append(TOPIC_NAMES[st.topic])
        if st.also_covered_by and st.kind != "research":
            bits.append("also in " + ", ".join(st.also_covered_by[:2]))
        return self.para(
            f'<font name="{self.f.sans_bold}" color="{hexa(name)}">{escape(self.clean(st.source))}</font>'
            f'&nbsp;&nbsp; {escape(self.clean("  ·  ".join(bits)))}', size, font=self.f.sans, color=rest, markup=True)

    def when(self, dt: datetime | None) -> str:
        return dt.astimezone(self.tz).strftime("%d %b, %H:%M") if dt else "date not given"

    def why(self, st: Story, size: float, label: Color = TEAL, color: Color = BODY) -> Paragraph:
        return self.para(f'<font name="{self.f.sans_bold}" size="{size * 0.86:.2f}" color="{hexa(label)}">Why it matters</font>'
                         f'&nbsp; {escape(self.clean(st.why))}', size, font=self.f.serif_italic, color=color, markup=True)

    def short_url(self, url: str, n: int = 52) -> str:
        parts = urlsplit(url)
        return shorten(parts.netloc.removeprefix("www.") + parts.path.rstrip("/"), n)

    def site(self, url: str) -> str:
        return shorten(urlsplit(url).netloc.removeprefix("www."), 34)

    def go(self, text: str, size: float) -> Paragraph:
        """A line that looks like a link. The tappable area itself is added around the whole item."""
        return self.para(f"<u>{escape(self.clean(text))}</u>", size, font=self.f.sans_bold, color=TEAL, markup=True)

    def label(self, x: float, y: float, text: str, size: float = 8, color: Color = TEAL, font: str = "",
              right: bool = False) -> None:
        self.c.setFont(font or self.f.sans_bold, size)
        self.c.setFillColor(color)
        (self.c.drawRightString if right else self.c.drawString)(x, y, self.clean(text))

    # ---- fitting ---------------------------------------------------------------
    def scale_for(self, cells: Sequence[tuple[Build, float]], height: float, hi: float, lo: float = 0.8) -> float:
        """The largest type scale at which every (build, width) cell fits in `height`."""
        s = hi
        while s >= lo - 1e-6:
            if all(measure(b(s), w) <= height for b, w in cells):
                return s
            s -= 0.04
        raise LayoutError(f"text needs more than {height:.0f}pt at the smallest size")

    def put(self, flow: Sequence[Flowable], x: float, top: float, width: float) -> float:
        for f in flow:
            _, h = f.wrap(width, 10_000)
            top -= h
            f.drawOn(self.c, x, top)
        return top

    def fitted(self, build: Build, x: float, top: float, width: float, height: float, hi: float = 1.3) -> float:
        return self.put(build(self.scale_for([(build, width)], height, hi)), x, top, width)

    def grid(self, variants: Sequence[Sequence[Build]], top: float, bottom: float, *, cols: int = 2, hi: float = 1.3,
             side: float = 0, max_row: float = 1e9, then: Callable[[int, float, float, float, float], None] | None = None) -> float:
        """Cells in rows as tall as their text needs, one shared type size, hairlines between rows. `side` keeps room at the
        right of each cell; `then` runs for every cell (to add its link). `variants` run from fullest to shortest: the
        first that fits at a comfortable size is used. Returns the bottom edge."""
        count = len(variants[0])
        rows = math.ceil(count / cols)
        cw = (CW - GAP * (cols - 1)) / cols
        room = min(top - bottom, max_row * rows)
        # a last cell with no neighbour takes the full width
        widths = [CW if i == count - 1 and i % cols == 0 else cw for i in range(count)]

        def heights(builds: Sequence[Build], s: float) -> list[float]:
            cells = [measure(b(s), w - side) + 24 for b, w in zip(builds, widths)]
            return [max(cells[r * cols:(r + 1) * cols]) for r in range(rows)]
        for n, builds in enumerate(variants):
            s, low = hi, 0.76 if n == len(variants) - 1 else 0.92
            while sum(tall := heights(builds, s)) > room and s >= low:
                s -= 0.02
            if s >= low:
                break
        else:
            raise LayoutError("the stories do not fit")
        spare = (room - sum(tall)) / rows
        y = top
        for r in range(rows):
            rh = tall[r] + spare
            for i in range(r * cols, min(count, (r + 1) * cols)):
                x = M + (i % cols) * (cw + GAP)
                self.hair(x, y, widths[i])
                self.put(builds[i](s), x, y - 11, widths[i] - side)
                if then:
                    then(i, x, y - 11, widths[i], rh)
            y -= rh
        return y

    def hair(self, x: float, y: float, w: float, color: Color = RULE, t: float = 0.7) -> None:
        self.c.setStrokeColor(color)
        self.c.setLineWidth(t)
        self.c.line(x, y, x + w, y)

    def box(self, x: float, y: float, w: float, h: float, color: Color, r: float = 0) -> None:
        self.c.setFillColor(color)
        self.c.roundRect(x, y, w, h, r, stroke=0, fill=1) if r else self.c.rect(x, y, w, h, stroke=0, fill=1)

    def link(self, url: str, x: float, y: float, w: float, h: float) -> None:
        self.c.linkURL(url, (x, y, x + w, y + h), relative=0)

    def button(self, x: float, y: float, text: str, url: str, fill: Color, ink: Color) -> None:
        """A clearly tappable link: (x, y) is its lower left corner."""
        text, size = self.clean(text), 9.5
        w = stringWidth(text, self.f.sans_bold, size) + 26
        self.box(x, y, w, 25, fill, 12.5)
        self.label(x + 13, y + 9, text, size, ink)
        self.link(url, x, y, w, 25)

    def cup_side(self, x: float, y: float, s: float, level: float, line: Color, fill: Color) -> None:
        """A small cup seen from the side, filled to `level` (0..1)."""
        c = self.c

        def outline():
            p = c.beginPath()
            p.moveTo(x, y + s)
            p.lineTo(x + s * 1.1, y + s)
            p.lineTo(x + s * 0.95, y + s * 0.18)
            p.curveTo(x + s * 0.92, y, x + s * 0.18, y, x + s * 0.15, y + s * 0.18)
            p.close()
            return p
        c.saveState()
        c.clipPath(outline(), stroke=0, fill=0)
        self.box(x, y, s * 1.2, s * level, fill)
        c.restoreState()
        c.setStrokeColor(line)
        c.setLineWidth(0.9)
        c.drawPath(outline(), stroke=1, fill=0)
        c.arc(x + s * 0.82, y + s * 0.3, x + s * 1.42, y + s * 0.85, startAng=-80, extent=165)

    def cup_top(self, cx: float, cy: float, r: float) -> None:
        """The cover picture: a cup from above. The ring on the saucer is the day's reading, one arc per
        source, and the latte art is drawn from the date, so no two issues look the same."""
        c = self.c
        c.saveState()
        c.setFillColor(ROAST)
        c.circle(cx, cy, r, stroke=0, fill=1)
        counts = [n for _, n in self.ed.by_source] or [1]
        total, ang = sum(counts), 90.0
        tones = [CREMA, HexColor("#f6e3c4"), HexColor("#3f9b93"), HexColor("#c4683a"), HexColor("#9d8576")]
        c.setLineWidth(r * 0.055)
        for i, n in enumerate(counts):
            sweep = 360 * n / total
            c.setStrokeColor(tones[i % len(tones)])
            rr = r * 0.9
            if sweep > 2.4:
                c.arc(cx - rr, cy - rr, cx + rr, cy + rr, startAng=ang - sweep + 1.2, extent=sweep - 2.4)
            ang -= sweep
        # handle, cup, coffee
        c.saveState()
        c.translate(cx, cy)
        c.rotate(152)
        self.box(r * 0.5, -r * 0.09, r * 0.36, r * 0.18, MILK, r * 0.08)
        c.restoreState()
        c.setFillColor(MILK)
        c.circle(cx, cy, r * 0.66, stroke=0, fill=1)
        for i in range(14):
            t = i / 13
            c.setFillColor(Color(0.36 + 0.36 * t, 0.19 + 0.24 * t, 0.10 + 0.13 * t))
            c.circle(cx, cy, r * (0.6 - 0.10 * t), stroke=0, fill=1)
        # latte art: a leaf with a date-dependent number of layers, lean and tilt
        rng = random.Random(self.ed.day.toordinal())
        layers, lean, tilt = rng.choice([5, 6, 7]), rng.uniform(0.8, 1.1), rng.uniform(-28, 28)
        c.translate(cx, cy)
        c.rotate(tilt)
        k = r * 0.44
        c.setFillColor(HexColor("#fbf1e2"))
        c.setStrokeColor(HexColor("#fbf1e2"))
        c.setLineWidth(0.4)                  # closes the hairline seam between the two halves
        for i in range(layers):
            t = i / layers
            y = -k * 0.78 + t * k * 1.45
            w = k * lean * (0.86 - 0.62 * t) * (0.55 if i == 0 else 1)
            h = k * 1.5 / layers
            for sgn in (-1, 1):
                p = c.beginPath()
                p.moveTo(0, y)
                p.curveTo(sgn * w * 0.5, y - h * 0.15, sgn * w, y + h * 0.5, sgn * w * 0.96, y + h * 1.25)
                p.curveTo(sgn * w * 0.7, y + h * 0.75, sgn * w * 0.3, y + h * 0.55, 0, y + h * 0.62)
                p.close()
                c.drawPath(p, stroke=1, fill=1)
        p = c.beginPath()                    # the heart at the tip
        tip = k * 0.62
        p.moveTo(0, tip)
        p.curveTo(k * 0.34, tip + k * 0.16, k * 0.2, tip + k * 0.42, 0, tip + k * 0.26)
        p.curveTo(-k * 0.2, tip + k * 0.42, -k * 0.34, tip + k * 0.16, 0, tip)
        c.drawPath(p, stroke=1, fill=1)
        c.restoreState()

    # ---- page furniture --------------------------------------------------------
    def date_label(self) -> str:
        return self.ed.day.strftime("%A, %d %B %Y")

    def issue_label(self) -> str:
        return {"real": "", "preview": "Preview",
                "sample": "Sample edition"}[self.ed.kind]

    def footer(self, n: int) -> None:
        self.cup_side(M, 21, 11, (PAGES - n + 1) / PAGES * 0.86, ESPRESSO, CREMA)
        note = {"sample": "Sample edition: made-up test stories, not real news.",
                "preview": "Preview: real news, not counted as today's edition."}.get(self.ed.kind, self.ed.tagline)
        self.label(M + 24, 24, note, 7.5, MUTED, self.f.sans)
        self.label(W - M, 24, f"Page {n} of {PAGES}", 7.5, MUTED, self.f.sans, right=True)

    def open_page(self, title: str, note: str) -> float:
        """Background, running head and page title. Returns the y where content starts."""
        self.box(0, 0, W, H, PAPER)
        self.running_head(ESPRESSO, MUTED)
        self.label(M, H - 84, title, 38, INK, self.f.serif_bold)
        self.label(M, H - 103, note, 11.5, MUTED, self.f.serif_italic)
        return H - 122

    def running_head(self, name: Color, rest: Color) -> None:
        self.label(M, H - 32, self.ed.publication, 10, name, self.f.serif_bold)
        self.label(W - M, H - 32, self.date_label(), 8, rest, self.f.sans, right=True)

    def quiet_note(self, text: str, top: float) -> float:
        flow = [self.para(text, 14, font=self.f.serif_italic)]
        h = measure(flow, CW - 40) + 36
        self.box(M, top - h, CW, h, MILK, 8)
        self.put(flow, M + 20, top - 16, CW - 40)
        return top - h

    # ---- page 1: front page ----------------------------------------------------
    def page1(self) -> None:
        ed, c = self.ed, self.c
        band = 506.0 if len(ed.headlines) < 4 else 474.0
        self.box(0, 0, W, H, PAPER)
        self.box(0, H - band, W, band, ESPRESSO)
        lw = 306.0
        if self.cover:
            photo = band_image(self.cover, W, band, (M + lw + 6) / W, 150 / band)
            c.drawImage(ImageReader(photo), 0, H - band, W, band)
        else:
            c.saveState()                     # no photos: the drawn cup, which may bleed off the right edge
            p = c.beginPath()
            p.rect(0, H - band, W, band)
            c.clipPath(p, stroke=0, fill=0)
            self.cup_top(W - 78, H - band + 200, 150)
            c.restoreState()
        x = M
        if ed.serial:                          # the number in a badge, the date beside it
            wide = stringWidth(ed.serial, self.f.sans_bold, 10.5) + 18
            self.box(M, H - 38, wide, 19, CREMA, 9.5)
            self.label(M + 9, H - 32.2, ed.serial, 10.5, ESPRESSO)
            x += wide + 10
        self.label(x, H - 32, self.date_label(), 9.5 if ed.serial else 8.5, MILK, self.f.sans)
        self.label(W - M, H - 32, self.issue_label(), 8.5, CREMA, right=True)
        name = self.clean(ed.publication)
        size = min(96.0, 100 * CW / stringWidth(name, self.f.serif_bold, 100))
        base = H - 44 - size * 0.72
        self.label(M - size * 0.02, base, name, size, WHITE, self.f.serif_bold)
        self.label(M, base - 24, ed.tagline, 13, HexColor("#d9c3b2"), self.f.serif_italic)
        top, bottom = base - 52, H - band + 26

        if ed.quiet:
            self.fitted(lambda s: [
                self.head("A quiet news day.", 34 * s, WHITE), Spacer(1, 12 * s),
                self.para("Nothing from the last 48 hours cleared our bar for the front page, and we would rather print "
                          "less than pad it. The lesson, the reading list and the questions are all still here.",
                          12.5 * s, color=MILK)], M, top, lw, top - bottom)
            self.contents(H - band - 34, FOOT)
            return self.footer(1)

        lead = ed.headlines[0]
        self.fitted(lambda s: [
            self.head(lead.title, 27 * s, WHITE), Spacer(1, 9 * s),
            self.meta(lead, 8 * min(s, 1.1), CREMA, HexColor("#d9c3b2")), Spacer(1, 9 * s),
            self.para(lead.summary or "The publisher gave no summary. Follow the link to read the original.", 11 * s, color=MILK),
            Spacer(1, 8 * s), self.why(lead, 10.2 * s, CREMA, HexColor("#e6d5c7"))],
            M, top, lw, top - bottom - 36, hi=1.24)
        self.link(lead.url, M, bottom + 30, lw, top - bottom - 30)
        self.button(M, bottom - 2, f"Read the full story at {self.site(lead.url)}", lead.url, CREMA, ESPRESSO)

        rest = ed.headlines[1:]
        if not rest:
            self.contents(H - band - 34, FOOT)
            return self.footer(1)
        seen, fresh = {lead.why}, []
        for st in rest:                         # the same "why" twice on one page is noise
            fresh.append(st.why not in seen)
            seen.add(st.why)
        variants = [[self.story(st, 13.4, 9.6, why=w and why, chars=n, url=True) for st, w in zip(rest, fresh)]
                    for n, why in ((420, True), (420, False), (220, True), (220, False), (130, False), (0, False))]

        def tap(i: int, x: float, y: float, cw: float, rh: float) -> None:
            self.link(rest[i].url, x, y - rh + 14, cw, rh - 14)
        self.grid(variants, H - band - 18, FOOT - 2, then=tap, hi=1.24)
        self.footer(1)

    def story(self, st: Story, title: float, body: float, why: bool = False, chars: int = 420,
              url: bool = False) -> Build:
        summary = extractive_summary(st.summary, chars) if st.summary and chars else ""

        def build(s: float) -> list[Flowable]:
            out = [self.meta(st, 7.4 * min(s, 1.1)), Spacer(1, 4 * s), self.head(st.title, title * s)]
            if summary:
                out += [Spacer(1, 5 * s), self.para(summary, body * s)]
            if why:
                out += [Spacer(1, 4 * s), self.why(st, body * 0.95 * s)]
            if url:
                out += [Spacer(1, 4 * s), self.go(f"Read it at {self.site(st.url)}", 8.2 * min(s, 1.1))]
            return out
        return build

    def contents(self, top: float, bottom: float) -> None:
        ed = self.ed
        rows = [("More stories", f"{len(ed.also)} more from the last two days" if ed.also else "and where the news came from", 2),
                (ed.concept.name, "today's idea, and five things to study", 3),
                ("Research radar", f"{len(ed.research)} papers worth a look" if ed.research else "no new papers today", 4),
                ("Think it over", "questions about today's paper, and a list of ten", 5)]
        self.label(M, top, "Inside", 9)
        rh = min(56.0, (top - 14 - bottom) / len(rows))
        for i, (a, b, n) in enumerate(rows):
            y = top - 14 - i * rh
            self.hair(M, y, CW)
            self.label(M, y - rh * 0.6, shorten(a, 40), 17, INK, self.f.serif_bold)
            self.label(W - M - 40, y - rh * 0.58, b, 9.5, MUTED, self.f.sans, right=True)
            self.label(W - M, y - rh * 0.6, str(n), 17, TEAL, self.f.serif_bold, right=True)

    # ---- page 2: more stories --------------------------------------------------
    def page2(self) -> None:
        ed = self.ed
        top = self.open_page("More stories", "Also worth knowing from the last two days")
        strip, y = 178.0, top
        if ed.also:
            def tap(i: int, x: float, y: float, cw: float, rh: float) -> None:
                self.link(ed.also[i].url, x, y - rh + 14, cw, rh - 14)

            y = self.grid([[self.story(s, 12.8, 10, chars=n, url=True) for s in ed.also] for n in (240, 160, 110, 0)], top, FOOT + strip + 6, then=tap, hi=1.5, max_row=200)
        else:
            y = self.quiet_note("No other stories cleared the bar today. Better a short page than a padded one.", top)
        self.sources(min(y - 14, FOOT + 360), FOOT + 4)     # spare room goes to the chart
        self.footer(2)

    def sources(self, top: float, bottom: float) -> None:
        """Where the day's reading came from: a plain bar chart of fresh articles per source."""
        ed = self.ed
        printed = len(ed.headlines) + len(ed.also) + len(ed.research)
        self.box(M, bottom, CW, top - bottom, MILK, 8)
        x, y = M + 18, top - 46
        self.label(x, y, str(ed.scanned), 38, INK, self.f.serif_bold)
        self.put([self.para("fresh articles read in the last 48 hours to choose these "
                            f"<b>{printed}</b>. Nobody paid to be here.", 10, markup=True)], x, y - 10, 128)
        rows = ed.by_source[:8 if top - bottom < 230 else 14]
        if not rows:
            return
        bx, right = M + 290, W - M - 44
        rh = (top - bottom - 28) / max(len(rows), 7)
        peak = max(n for _, n in rows)
        for i, (name, n) in enumerate(rows):
            yy = top - 14 - (i + 1) * rh + rh * 0.3
            self.label(bx - 8, yy, shorten(name, 26), 8, BODY, self.f.sans, right=True)
            w = max(2.0, (right - bx) * n / peak)
            self.box(bx, yy - 2, w, min(14.0, rh * 0.62), TEAL, 1.5)
            self.label(bx + w + 5, yy, str(n), 8, INK)

    # ---- page 3: understanding -------------------------------------------------
    def page3(self) -> None:
        ed, k = self.ed, self.ed.concept
        panel = 440.0
        self.box(0, 0, W, H, PAPER)
        self.box(0, H - panel, W, panel, CREMA)
        self.running_head(ESPRESSO, ESPRESSO)
        self.label(M, H - 66, "Understanding AI: today's idea", 13, ROAST, self.f.serif_italic)
        res = k.resources[0]
        top, floor = H - 78, H - panel + 24
        low = 146.0                           # the lower strip: two notes and the link
        self.fitted(lambda s: [self.head(k.name, 40 * min(s, 1.2), ESPRESSO), Spacer(1, 12 * s),
                               self.para(k.what, 14.5 * s, color=ESPRESSO, lead=1.4)],
                    M, top, CW, top - floor - low - 14, hi=1.52)
        nw = (CW - GAP) / 2
        notes: list[Build] = [lambda s, a=a, b=b: [self.para(a, 9 * s, font=self.f.sans_bold, color=ESPRESSO), Spacer(1, 4 * s),
                                                  self.para(b, 10.6 * s, color=ESPRESSO)]
                              for a, b in (("Why it is interesting", k.interesting), ("Try it", k.task))]
        s = self.scale_for([(b, nw) for b in notes], low - 50, 1.2, 0.72)
        for i, b in enumerate(notes):
            x = M + i * (nw + GAP)
            self.hair(x, floor + low, nw, ESPRESSO, 1)
            self.put(b(s), x, floor + low - 10, nw)
        self.button(M, floor + 5, "Go deeper: " + shorten(res.title, 64), res.url, ESPRESSO, WHITE)
        if ed.concept_seen_in:
            self.label(M, H - panel + 11, "In today's news: " + shorten(ed.concept_seen_in, 92), 7.8, ROAST, self.f.sans)

        top = H - panel - 34
        self.label(M, top, "Study five", 22, INK, self.f.serif_bold)
        self.label(W - M, top, "about 20 minutes each", 10.5, MUTED, self.f.serif_italic, right=True)
        top -= 14
        rh = (top - FOOT) / 5
        nx = M + 34

        def left(c) -> Build:
            return lambda s: [self.head(c.name, 12.4 * s), Spacer(1, 2 * s), self.para(c.task, 9.8 * s, lead=1.28)]

        def right(c) -> Build:
            r = c.resources[0]
            return lambda s: [self.para(r.title, 9 * s, font=self.f.sans, color=INK, lead=1.25),
                              self.go(self.short_url(r.url, 34), 7.8 * s)]
        lw, rw = CW - 34 - 190, 170.0
        s = self.scale_for([(left(x), lw) for x in ed.study] + [(right(x), rw) for x in ed.study], rh - 13, 1.12, 0.72)
        for i, item in enumerate(ed.study):
            y = top - i * rh
            self.hair(M, y, CW)
            self.label(M, y - 27, str(i + 1), 24, CREMA, self.f.serif_bold)
            self.put(left(item)(s), nx, y - 8, lw)
            self.put(right(item)(s), W - M - rw, y - 9, rw)
            self.link(item.resources[0].url, W - M - rw, y - rh + 4, rw, rh - 6)
        self.footer(3)

    # ---- page 4: research ------------------------------------------------------
    def page4(self) -> None:
        ed = self.ed
        top = self.open_page("Research radar", "New papers worth a look, in the authors' own words")
        note_h = 44.0
        bottom = FOOT + note_h
        if not ed.research:
            self.quiet_note("No research papers cleared the bar in the last 48 hours. "
                            "A good day to go back to one you saved.", top)
        else:
            lead, rest = ed.research[0], ed.research[1:]
            ph = 250.0 if rest else 330.0
            self.box(M, top - ph, CW, ph, ESPRESSO, 10)
            tw = CW - 44
            self.fitted(lambda s: [
                self.head(lead.title, 21 * s, WHITE), Spacer(1, 8 * s),
                self.meta(lead, 8 * min(s, 1.1), CREMA, HexColor("#d9c3b2")), Spacer(1, 8 * s),
                self.para(lead.summary or "No abstract was given in the feed.", 11 * s, color=MILK), Spacer(1, 7 * s),
                self.why(lead, 10 * s, CREMA, HexColor("#e6d5c7"))], M + 22, top - 18, tw, ph - 68, hi=1.25)
            self.link(lead.url, M + 22, top - ph + 46, tw, ph - 60)
            self.button(M + 22, top - ph + 16, f"Read the paper at {self.site(lead.url)}", lead.url, CREMA, ESPRESSO)
            if rest:
                def tap(i: int, x: float, y: float, cw: float, rh: float) -> None:
                    self.link(rest[i].url, x, y - rh + 14, cw, rh - 14)

                self.grid([[self.story(s, 13, 10, chars=n, url=True) for s in rest] for n in (420, 260, 150, 0)], top - ph - 22, bottom, then=tap, hi=1.3)
        self.put([self.para(
            "How this paper is made: stories come from publishers' own feeds and are summarised by taking their opening sentences, "
            "never rewritten. \"Why it matters\" lines are rule-based, not opinion. Always check the original.",
            7.8, font=self.f.sans, color=MUTED)], M, FOOT + 30, CW)
        self.footer(4)

    # ---- page 5: think it over -------------------------------------------------
    def page5(self) -> None:
        ed, c = self.ed, self.c
        top = self.open_page("Think it over", "Brainstorm on what you just read. There are no right answers, so write badly and quickly.")
        if self.notebook_url:
            text = "Answer online, saved as you type"
            self.button(W - M - stringWidth(text, self.f.sans_bold, 9.5) - 26, H - 80, text, self.notebook_url, TEAL, WHITE)
        form = c.acroForm
        todo_h = 226.0
        qs = ed.questions

        def ask(q) -> Build:
            def build(s: float) -> list[Flowable]:
                out = [self.para(q.text, 12.6 * s, font=self.f.serif_bold, color=INK, lead=1.2)]
                if q.about:
                    out += [Spacer(1, 3 * s), self.para(shorten(q.about, 128) + (f" ({q.where})" if q.where else ""),
                                                        7.8 * s, font=self.f.sans, color=TEAL, lead=1.25)]
                return out
            return build
        rows = math.ceil(len(qs) / 2)
        bottom = FOOT + todo_h
        rh, cw = (top - bottom) / rows, (CW - GAP) / 2
        for lines in (5, 4, 3, 2):              # as much writing room as the questions leave
            try:
                s = self.scale_for([(ask(q), cw - 26) for q in qs], rh - 18 - lines * 17, 1.1, 0.96 if lines > 2 else 0.7)
                break
            except LayoutError:
                if lines == 2:
                    raise
        for i, q in enumerate(qs):
            r, k = divmod(i, 2)
            x, y = M + k * (cw + GAP), top - r * rh
            self.hair(x, y, cw, INK, 1)
            self.label(x, y - 25, str(i + 1), 21, CREMA, self.f.serif_bold)
            self.put(ask(q)(s), x + 26, y - 9, cw - 26)
            form.textfield(name=f"answer{i + 1}", tooltip=q.text, x=x, y=y - rh + 12, width=cw, height=lines * 17,
                           fontName="Helvetica", fontSize=10, fieldFlags="multiline", maxlen=4000, borderWidth=0.6,
                           borderColor=RULE, fillColor=WHITE, textColor=INK, forceBorder=True)

        y0 = FOOT + todo_h - 24
        self.box(M - 14, FOOT - 4, CW + 28, todo_h - 4, MILK, 10)
        self.label(M, y0 - 14, "Today's ten", 18, INK, self.f.serif_bold)
        self.label(W - M, y0 - 14, "tick them off as you go", 10, MUTED, self.f.serif_italic, right=True)
        items = ed.todo
        ty = y0 - 28
        trh = (ty - FOOT) / 5
        cells: list[Build] = [lambda s, t=t: [self.para(t, 9.8 * s, lead=1.22)] for t in items]
        s = self.scale_for([(b, cw - 20) for b in cells], trh - 4, 1.08, 0.72)
        for i, b in enumerate(cells):
            k, r = divmod(i, 5)
            x, y = M + k * (cw + GAP), ty - r * trh
            form.checkbox(name=f"todo{i + 1}", tooltip=items[i], x=x, y=y - 13, size=12, buttonStyle="check", borderWidth=1,
                          borderColor=ESPRESSO, fillColor=WHITE, textColor=TEAL, forceBorder=True)
            self.put(b(s), x + 20, y - 0.5, cw - 20)
        self.footer(5)


def hexa(color: Color) -> str:
    return "#" + color.hexval()[2:]


def build_pdf(ed: Edition, path: Path, fonts: FontSet, tz: tzinfo, notebook_url: str = "", cover: Cover | None = None) -> int:
    """Write the PDF and return its page count (always PAGES; LayoutError if the text cannot fit)."""
    c = Canvas(str(path), pagesize=A4)
    r = Renderer(ed, fonts, tz, c)
    r.notebook_url, r.cover = notebook_url, cover
    c.setTitle(f"{ed.publication} - {r.date_label()}")
    c.setAuthor(ed.publication)
    c.setSubject("Daily AI and machine learning briefing")
    c.setCreator("AI Over Coffee")
    pages = [("Front page", r.page1), ("More stories", r.page2), ("Understanding AI", r.page3),
             ("Research radar", r.page4), ("Think it over", r.page5)]
    for i, (name, draw) in enumerate(pages):
        c.bookmarkPage(f"p{i}")
        c.addOutlineEntry(name, f"p{i}", 0)
        draw()
        c.showPage()
    c.save()
    return len(pages)
