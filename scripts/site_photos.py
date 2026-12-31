#!/usr/bin/env python3
"""Make small web copies of the front-page photos for the notebook page: site/photos/*.webp and photos.json.
Run by .github/workflows/pages.yml when the page is published. The copies are not kept in git."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image, ImageEnhance, ImageFilter  # noqa: E402

from aoc.pdf.covers import load_covers  # noqa: E402

SIZES = {"": 1600, "-s": 800}


def main(out: Path = ROOT / "site" / "photos") -> int:
    out.mkdir(parents=True, exist_ok=True)
    listed = []
    for c in load_covers(ROOT):
        im = Image.open(c.path).convert("RGB")
        if c.flip:
            im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        for suffix, width in SIZES.items():
            w = min(width, im.width)
            im.resize((w, round(im.height * w / im.width)), Image.Resampling.LANCZOS).save(out / f"{c.name}{suffix}.webp", quality=78, method=4)
        soft = im.resize((480, round(im.height * 480 / im.width)), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(3.5))
        ImageEnhance.Brightness(soft).enhance(0.62).save(out / f"{c.name}-b.webp", quality=80, method=4)       # behind the cup
        listed.append({"name": c.name, "x": c.x, "scene": c.scene})
    (out / "photos.json").write_text(json.dumps(listed), encoding="utf-8")
    print(f"{len(listed)} photos ready in {out}")
    return 0 if listed else 1


if __name__ == "__main__":
    sys.exit(main())
