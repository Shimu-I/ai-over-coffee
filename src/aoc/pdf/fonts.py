"""Find good TrueType fonts already on the machine and register them with ReportLab."""

from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# (display name, [regular, bold, italic, bold-italic])
SERIF = [
    ("Liberation Serif", ["LiberationSerif-Regular.ttf", "LiberationSerif-Bold.ttf", "LiberationSerif-Italic.ttf", "LiberationSerif-BoldItalic.ttf"]),
    ("Crimson Text", ["CrimsonText-Regular.ttf", "CrimsonText-Bold.ttf", "CrimsonText-Italic.ttf", "CrimsonText-BoldItalic.ttf"]),
    ("DejaVu Serif Condensed", ["DejaVuSerifCondensed.ttf", "DejaVuSerifCondensed-Bold.ttf", "DejaVuSerifCondensed-Italic.ttf", "DejaVuSerifCondensed-BoldItalic.ttf"]),
    ("DejaVu Serif", ["DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSerif-Italic.ttf", "DejaVuSerif-BoldItalic.ttf"]),
]
SANS = [
    ("Liberation Sans", ["LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"]),
    ("DejaVu Sans Condensed", ["DejaVuSansCondensed.ttf", "DejaVuSansCondensed-Bold.ttf", "DejaVuSansCondensed-Oblique.ttf", "DejaVuSansCondensed-BoldOblique.ttf"]),
    ("DejaVu Sans", ["DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"]),
]


class FontError(Exception):
    pass


@dataclass
class FontSet:
    serif_name: str
    sans_name: str
    serif: str
    serif_bold: str
    serif_italic: str
    serif_bold_italic: str
    sans: str
    sans_bold: str
    sans_italic: str
    sans_bold_italic: str
    coverage: frozenset[int]


_CACHE: dict[str, FontSet] = {}


def _dirs(root: Path | None) -> list[Path]:
    home = Path.home()
    dirs = [home / ".fonts", home / ".local/share/fonts", Path("/usr/share/fonts"), Path("/usr/local/share/fonts")]
    if root is not None:
        dirs.insert(0, root / "assets" / "fonts")
    return [d for d in dirs if d.is_dir()]


def _index(root: Path | None) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for d in _dirs(root):
        for dirpath, _, files in os.walk(d):
            for f in files:
                if f.lower().endswith(".ttf"):
                    found.setdefault(f.lower(), Path(dirpath) / f)
    return found


def _pick(candidates, index) -> tuple[str, list[Path]] | None:
    for name, files in candidates:
        paths = [index.get(f.lower()) for f in files]
        if paths[0] and paths[1]:
            reg, bold = paths[0], paths[1]
            ital = paths[2] or reg
            bital = paths[3] or bold
            return name, [reg, bold, ital, bital]
    return None


def _register(prefix: str, paths: list[Path]) -> list[str]:
    names = [f"{prefix}", f"{prefix}-Bold", f"{prefix}-Italic", f"{prefix}-BoldItalic"]
    registered = set(pdfmetrics.getRegisteredFontNames())
    for n, p in zip(names, paths):
        if n not in registered:
            pdfmetrics.registerFont(TTFont(n, str(p)))
    pdfmetrics.registerFontFamily(prefix, normal=names[0], bold=names[1], italic=names[2], boldItalic=names[3])
    return names


def get_fonts(root: Path | None = None) -> FontSet:
    key = str(root)
    if key in _CACHE:
        return _CACHE[key]
    index = _index(root)
    serif = _pick(SERIF, index)
    sans = _pick(SANS, index)
    if not serif or not sans:
        raise FontError(
            "No usable TrueType fonts found. Install some with:  sudo apt install fonts-liberation fonts-dejavu"
        )
    s_names = _register("AOCSerif", serif[1])
    n_names = _register("AOCSans", sans[1])
    cov_serif = set(pdfmetrics.getFont(s_names[0]).face.charToGlyph)
    cov_sans = set(pdfmetrics.getFont(n_names[0]).face.charToGlyph)
    fs = FontSet(serif[0], sans[0], *s_names, *n_names, frozenset(cov_serif & cov_sans))
    _CACHE[key] = fs
    return fs


def serif_files(root: Path | None = None) -> tuple[str, str]:
    """The bold and italic serif font files, for drawing words into a picture."""
    found = _pick(SERIF, _index(root))
    if not found:
        raise FontError("no serif font found")
    return str(found[1][1]), str(found[1][2])


def sanitize(text: str, coverage: frozenset[int]) -> str:
    """Make text safe for the chosen fonts: drop invisible/emoji characters, fall back to
    plain letters for accents the font lacks, and show one '?' per run of anything else."""
    out: list[str] = []
    prev_unknown = False
    for ch in unicodedata.normalize("NFC", text):
        o = ord(ch)
        cat = unicodedata.category(ch)
        if ch in "\n\r\t":
            ch, o, cat = " ", 32, "Zs"
        if cat in ("Cc", "Cf", "Cs", "Co") or o >= 0x1F000 or 0xFE00 <= o <= 0xFE0F:
            continue
        if o in coverage:
            out.append(ch)
            prev_unknown = False
            continue
        base = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
        if base:
            out.append(base)
            prev_unknown = False
        elif not prev_unknown:
            out.append("?")
            prev_unknown = True
    return "".join(out)
