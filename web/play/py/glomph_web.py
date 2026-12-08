"""Glomph Maze in the browser: starts a session on the stand-in curses screen.

The page calls start(), gets back the session generator, and calls
next() on it from a timer: each value is the number of seconds to wait
before the next frame (see drive() in glomph/__main__.py).
"""

from __future__ import annotations

import json
import os

os.environ.setdefault("GLOMPH_SCORES", "/home/pyodide/glomph-scores.json")

import curses  # the stand-in in this folder  # noqa: E402

from glomph import CREDITS_SHORT  # noqa: E402
from glomph.__main__ import DEFAULT_MAZE, Frames, Session, find_assets_dir, run_session  # noqa: E402
from glomph.cp437 import UDLR  # noqa: E402
from glomph.maze import find_mazes, load_maze, to_cp437  # noqa: E402
from glomph.renderer import View  # noqa: E402
from glomph.scores import best_score  # noqa: E402
from glomph.sound import SoundEngine  # noqa: E402
from glomph.tiles import load_tilesets  # noqa: E402

screen = curses.window(40, 100)
_assets = find_assets_dir()
_tilesets = load_tilesets(_assets)
sound = SoundEngine(enabled=True)


def maze_names() -> str:
    """Every maze as JSON: [[name, about], ...], the default first."""
    entries = []
    for path in find_mazes(_assets):
        try:
            about = load_maze(path)[0].metadata.about or ""
        except (ValueError, IndexError):
            continue
        entries.append([path.stem, about])
    entries.sort(key=lambda e: (e[0] != DEFAULT_MAZE, e[0]))
    return json.dumps(entries)


def box_table() -> str:
    """Box-drawing characters and their line weights, for the page to draw.

    Each value packs up, down, left and right in two bits each (0 none,
    1 single, 2 double), as MyMan's UDLR table does.
    """
    table = {}
    for code in range(0x2500, 0x2580):
        ch = chr(code)
        cp = to_cp437(ch)
        if cp and UDLR[cp]:
            table[ch] = UDLR[cp]
    return json.dumps(table)


def connect(draw: object, play: object, bleep: object) -> None:
    """Hook the page's drawing and sound functions to the stand-ins."""
    import simpleaudio

    try:
        from pyodide.ffi import to_js  # type: ignore[import-not-found]
    except ImportError:  # plain Python, as in the tests

        def to_js(data: bytes) -> bytes:
            return data

    curses.draw_row = lambda y, runs: draw(y, json.dumps(runs))  # type: ignore[operator]
    curses.beep_hook = bleep  # type: ignore[assignment]
    simpleaudio.play_hook = lambda data: play(to_js(data))  # type: ignore[operator]


def resize(rows: int, cols: int) -> None:
    screen.resize(rows, cols)


def start(maze: str, rows: int, cols: int) -> Frames:
    screen.resize(rows, cols)
    path = _assets / "mazes" / f"{maze or DEFAULT_MAZE}.txt"
    levels = load_maze(path)
    view = View(
        size="auto",
        best=best_score(path.stem),
        sound_on=sound.enabled,
        maze_name=path.stem,
        level_count=len(levels),
        credits=CREDITS_SHORT,
        tilesets=_tilesets,
    )
    session = Session(levels, path.stem, "normal", 3, None)
    return run_session(screen, session, sound, view, start_demo=False)
