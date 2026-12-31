"""Make what an itch.io page needs, in build/itch.

    python tools/itch.py

    glomph-maze-itch.zip  the browser version, to upload as the HTML game
    cover.png             the cover, 630 by 500
    glomph.pyz            the one-file game for a terminal, as a download
    pictures/             the screenshots

The page is itch/index.html. It uses the website's player (web/play), and
carries its own copy of Pyodide, so nothing comes from another server.
The game is the release in dist/, so build that first (README, Releases).
Needs Pillow for the cover, on a Mac for its lettering.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "itch"
CACHE = ROOT / "build" / "pyodide"
PYODIDE = "314.0.8"  # the version web/play/index.html loads
PYODIDE_FILES = {
    "pyodide.js": "d4e1e0f06c29162eadf0c3f323c746884242b257d1faa94760442a4ac929e9a1",
    "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
    "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
    "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}
PYODIDE_NOTE = f"""\
Pyodide {PYODIDE}, unchanged: Python for the browser.
Mozilla Public License 2.0, https://www.mozilla.org/MPL/2.0/
Source: https://github.com/pyodide/pyodide/tree/{PYODIDE}
It includes CPython, under the PSF licence: https://docs.python.org/3/license.html
"""

# Five by seven letters for the cover's title.
LETTERS = {
    "G": "01110 10001 10000 10111 10001 10001 01110",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "E": "11111 10000 10000 11110 10000 10000 11111",
}
INK, YELLOW, DOT = (14, 8, 34), (255, 255, 85), (255, 175, 135)


def pyodide_file(name: str) -> bytes:
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        url = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/{name}"
        for go in range(1, 5):  # a slow line can stall: give up after 20 quiet seconds and ask again
            print(f"fetching {name}, try {go}", flush=True)
            try:
                with urllib.request.urlopen(url, timeout=20) as reply:
                    data = reply.read()
                break
            except OSError as error:
                print(f"  {error}")
        else:
            sys.exit(f"Could not fetch {url}. Try again on a better connection.")
        path.write_bytes(data)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != PYODIDE_FILES[name]:
        sys.exit(f"{path} is not the file this was tested with. Delete it and try again.")
    return data


def make_zip() -> None:
    play = ROOT / "web" / "play"
    wheels = sorted((ROOT / "dist").glob("[!.]*.whl"))
    pyz = ROOT / "dist" / "glomph.pyz"
    if len(wheels) != 1 or not pyz.exists():
        sys.exit("Build the release first, with one version in dist/: python -m build && python tools/build_pyz.py")
    wheel = wheels[0]
    with zipfile.ZipFile(OUT / "glomph-maze-itch.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "itch" / "index.html", "index.html")
        for name in ("play.js", "play.css"):
            z.write(play / name, name)
        for name in ("curses.py", "simpleaudio.py", "glomph_web.py"):
            z.write(play / "py" / name, f"py/{name}")
        z.write(wheel, wheel.name)
        z.writestr("build.json", json.dumps({"wheel": wheel.name, "version": "itch"}))
        for name in PYODIDE_FILES:
            z.writestr(f"pyodide/{name}", pyodide_file(name))
        z.writestr("pyodide/LICENCE.txt", PYODIDE_NOTE)
    shutil.copyfile(pyz, OUT / "glomph.pyz")


def word(d: ImageDraw.ImageDraw, text: str, x: int, y: int, k: int, colour: tuple[int, int, int]) -> None:
    """Block letters, k pixels to a block."""
    for ch in text:
        if ch == " ":
            x += 3 * k
            continue
        for row, bits in enumerate(LETTERS[ch].split()):
            for col, bit in enumerate(bits):
                if bit == "1":
                    d.rectangle([x + col * k, y + row * k, x + (col + 1) * k - 1, y + (row + 1) * k - 1], fill=colour)
        x += 6 * k


def make_cover() -> None:
    w, h, s = 630, 500, 2  # drawn at twice the size
    art = Image.open(ROOT / "images" / "glomph-mascot.png").convert("RGB")
    wide = round(art.height * w / h)
    left = 715 - wide // 2  # Glomph in the middle
    img = art.crop((left, 0, left + wide, art.height)).resize((w * s, h * s), Image.Resampling.LANCZOS)
    shade = Image.new("L", (1, h * s), 0)
    for y in range(h * s):
        up, down = max(0.0, 1 - y / (h * s * 0.30)), max(0.0, (y / (h * s) - 0.80) / 0.20)
        shade.putpixel((0, y), round(230 * max(up**0.7, down**0.7)))
    img.paste(Image.new("RGB", img.size, INK), mask=shade.resize(img.size))
    d = ImageDraw.Draw(img)
    text, k = "GLOMPH MAZE", 18
    x = (w * s - (10 * 6 + 3 - 1) * k) // 2
    word(d, text, x + 8, 44 + 8, k, (20, 120, 60))
    word(d, text, x, 44, k, YELLOW)
    font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 42, index=1)
    line = "EAT THE DOTS. DODGE THE GHOSTS."
    d.text(((w * s - d.textlength(line, font=font)) / 2, h * s - 82), line, font=font, fill=DOT)
    img.resize((w, h), Image.Resampling.LANCZOS).save(OUT / "cover.png", optimize=True)


def main() -> None:
    (OUT / "pictures").mkdir(parents=True, exist_ok=True)
    make_zip()
    make_cover()
    for path in sorted((ROOT / "itch" / "pictures").glob("[!.]*.png")):
        shutil.copyfile(path, OUT / "pictures" / path.name)
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and not path.name.startswith("._"):
            print(f"{path.stat().st_size:>9}  {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
