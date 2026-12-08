"""Build glomph.pyz, a single file that runs with `python3 glomph.pyz`.

It holds the glomph package from the wheel in dist/ (mazes and tiles
included) and a small starter. Python can import code from a zip, but
the game reads its mazes as files, so on first run the starter copies
the package to a cache folder for this version and runs it from there.

Usage: python tools/build_pyz.py   (after `python -m build`)
"""

from __future__ import annotations

import sys
import tempfile
import zipapp
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STARTER = '''\
"""Start Glomph Maze from this single file (see tools/build_pyz.py)."""
import os
import sys
import zipfile
from pathlib import Path

VERSION = "{version}"


def cache_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "glomph-maze" / VERSION


def unpack(target: Path) -> None:
    archive = Path(sys.argv[0]).resolve()
    partial = target.with_name(target.name + ".partial")
    with zipfile.ZipFile(archive) as zf:
        for name in zf.namelist():
            if name.startswith("glomph/"):
                zf.extract(name, partial)
    partial.rename(target)


def main() -> None:
    if sys.version_info < (3, 10):
        sys.exit("Glomph Maze needs Python 3.10 or later.")
    try:
        import curses  # noqa: F401
    except ImportError:
        sys.exit("Python's curses module is missing. On Windows run: pip install windows-curses")
    target = cache_dir()
    if not (target / "glomph" / "__main__.py").exists():
        unpack(target)
    sys.path.insert(0, str(target))
    from glomph.__main__ import main as glomph_main

    glomph_main()


main()
'''


def main() -> None:
    wheels = sorted((ROOT / "dist").glob("glomph_maze-*.whl"))
    if not wheels:
        sys.exit("No wheel in dist/; run `python -m build` first.")
    wheel = wheels[-1]
    version = wheel.name.split("-")[1]
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "app"
        with zipfile.ZipFile(wheel) as zf:
            for name in zf.namelist():
                if name.startswith("glomph/"):
                    zf.extract(name, stage)
        (stage / "__main__.py").write_text(STARTER.format(version=version), encoding="utf-8")
        out = ROOT / "dist" / "glomph.pyz"
        zipapp.create_archive(stage, out, interpreter="/usr/bin/env python3", compressed=True)
    print(f"Built {out} ({out.stat().st_size // 1024} KB) for version {version}")


if __name__ == "__main__":
    main()
