#!/usr/bin/env python3
"""Take the header's cup pictures again from the 3D cup in design/cup. Only needed after changing that cup.
Run it, open http://127.0.0.1:8794 in a browser with 3D, wait for "Done", then stop it with Ctrl+C."""

import base64
import functools
import http.server
import io
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "cup"


class Studio(http.server.SimpleHTTPRequestHandler):
    def do_POST(self) -> None:
        name = self.path.strip("/")
        png = self.rfile.read(int(self.headers["Content-Length"])).split(b",", 1)[1]
        if not re.fullmatch(r"[0-6]|bean[0-2]", name):
            return self.send_error(404)
        im = Image.open(io.BytesIO(base64.b64decode(png))).convert("RGBA")
        im.save(OUT / f"{name}.webp", quality=82, method=6)
        if name.isdigit():
            im.resize((im.width // 2, im.height // 2), Image.Resampling.LANCZOS).save(OUT / f"{name}-s.webp", quality=82, method=6)
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    print("Open http://127.0.0.1:8794")
    http.server.ThreadingHTTPServer(("127.0.0.1", 8794), functools.partial(Studio, directory=str(ROOT / "design" / "cup"))).serve_forever()
