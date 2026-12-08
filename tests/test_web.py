"""The browser build's stand-ins for curses and simpleaudio, run in plain Python."""

import importlib
import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

WEB_PY = Path(__file__).parent.parent / "web" / "play" / "py"


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[ModuleType]:
    """glomph_web, with the stand-in curses in place of the real one."""
    monkeypatch.setenv("GLOMPH_SCORES", str(tmp_path / "scores.json"))
    saved = {name: sys.modules.pop(name) for name in list(sys.modules) if name == "curses" or name.startswith("glomph")}
    monkeypatch.syspath_prepend(str(WEB_PY))
    try:
        yield importlib.import_module("glomph_web")
    finally:
        for name in [n for n in sys.modules if n in ("curses", "simpleaudio", "glomph_web") or n.startswith("glomph")]:
            del sys.modules[name]
        sys.modules.update(saved)


def test_a_game_runs_on_the_stand_in_screen(web: ModuleType) -> None:
    import curses

    assert Path(curses.__file__).parent == WEB_PY
    drawn: list[int] = []
    web.connect(lambda y, runs: drawn.append(y), lambda data: None, lambda: None)
    names = json.loads(web.maze_names())
    assert names[0][0] == "maze" and len(names) > 200
    assert json.loads(web.box_table())["═"] == 0b1010

    frames = web.start("", 45, 120)
    started = time.monotonic()
    for count, delay in enumerate(frames):
        assert delay >= 0
        if count == 2:
            curses.push_key(ord("x"))  # leave the title screen
        if time.monotonic() - started > 1.0:
            break
        time.sleep(delay)
    assert drawn
    text = web.screen.text()
    assert "SCORE" in text and "DOTS" in text
