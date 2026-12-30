"""The front page's photo: a different one each day, darkened just enough for the text on it to be readable."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from pathlib import Path

import yaml
from PIL import Image

ESPRESSO = (42, 23, 18)
EPOCH = date(2026, 12, 30).toordinal()
PIXELS = 1240                # band width: 150 dots per inch on A4


@dataclass(frozen=True)
class Cover:
    path: Path
    x: float = 0.75          # where the subject is, 0 left to 1 right
    flip: bool = False
    scene: str = ""

    @property
    def name(self) -> str:
        return self.path.stem


def load_covers(root: Path) -> list[Cover]:
    folder = root / "assets" / "covers"
    try:
        notes = yaml.safe_load((folder / "photos.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        notes = {}
    out = []
    for p in sorted(folder.glob("*.jpg")):
        n = notes.get(p.stem) or {}
        out.append(Cover(p, float(n.get("x", 0.75)), bool(n.get("flip", False)), str(n.get("scene", p.stem))))
    return out


def _shuffled(covers: list[Cover], rng: random.Random, last: Cover | None) -> list[Cover]:
    """Every photo once, in random order, with no two of the same scene in a row if that is possible."""
    left, out = list(covers), []
    while left:
        ok = [c for c in left if not last or c.scene != last.scene] or [c for c in left if c != last] or left
        scene, n = Counter(c.scene for c in left).most_common(1)[0]
        if 2 * n > len(left):                        # this scene must be used now or it will pile up at the end
            ok = [c for c in ok if c.scene == scene] or ok
        last = rng.choice(ok)
        left.remove(last)
        out.append(last)
    return out


def cover_for(day: date, covers: list[Cover], previous: str = "") -> Cover | None:
    """The same day always gets the same photo. All photos are used before any comes back.
    `previous` is the last edition's photo: it is skipped even if photos were added or removed since."""
    if not covers:
        return None
    turn, place = divmod(max(0, day.toordinal() - EPOCH), len(covers))
    order: list[Cover] = []
    for t in range(turn + 1):
        order = _shuffled(covers, random.Random(f"covers {t}"), order[-1] if order else None)
    pick = order[place]
    if pick.name == previous and len(covers) > 1:
        pick = order[(place + 1) % len(order)]
    return pick


# ---- making text readable ----------------------------------------------------------------

def luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = ((v / 255 / 12.92) if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def brightest(im: Image.Image, box: tuple[float, float, float, float]) -> float:
    """Luminance of the bright end of an area given in fractions (its brightest 2% may be specks)."""
    w, h = im.size
    part = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h))).resize((60, 40), Image.Resampling.BOX)
    values = sorted(luminance(p) for p in part.get_flattened_data())
    return values[int(len(values) * 0.98)]


def _ramp(v: float, a: float, b: float) -> float:
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _shade(im: Image.Image, left: float, top: float, column: float, head: float) -> Image.Image:
    """Lay espresso over the photo: `left` strong across the text column, `top` strong behind the title, fading out."""
    n = 96
    mask = Image.new("L", (n, n))
    mask.putdata([round(255 * max(left * (1 - _ramp(i / n, column, column + 0.3)),
                                  top * (1 - _ramp(j / n, head, head + 0.22)), 0.12))
                  for j in range(n) for i in range(n)])
    return Image.composite(Image.new("RGB", im.size, ESPRESSO), im, mask.resize(im.size, Image.Resampling.BICUBIC))


def band_image(cover: Cover, width: float, height: float, column: float, head: float) -> BytesIO:
    """A JPEG that fills width x height. `column`: how far across the story text reaches; `head`: how far down
    the title reaches (both fractions). Shading grows until small text passes 4.5:1 and the title 3:1."""
    im = Image.open(cover.path).convert("RGB")
    if cover.flip:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    w, h = im.size
    cw = min(w, h * width / height)
    ch = cw * height / width
    x0 = min(max(cover.x * w - 0.8 * cw, 0), w - cw)       # the subject sits right of the text
    im = im.crop((round(x0), round((h - ch) / 2), round(x0 + cw), round((h + ch) / 2)))
    im = im.resize((PIXELS, round(PIXELS * height / width)), Image.Resampling.LANCZOS)
    left = top = 0.45
    out = _shade(im, left, top, column, head)
    while left < 0.96 and brightest(out, (0, head, column, 1)) > 0.055:
        left += 0.03
        out = _shade(im, left, top, column, head)
    while top < 0.96 and (brightest(out, (0, 0, 1, 0.09)) > 0.055 or brightest(out, (0, 0.09, 1, head)) > 0.2):
        top += 0.03
        out = _shade(im, left, top, column, head)
    buf = BytesIO()
    out.save(buf, "JPEG", quality=86, optimize=True)
    buf.seek(0)
    return buf
