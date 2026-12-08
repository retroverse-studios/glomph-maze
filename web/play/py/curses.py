"""A stand-in for curses in the browser (Pyodide has no curses).

It implements the part of curses Glomph Maze uses: one window, colour
pairs, a few attributes and non-blocking keys. The window is a grid of
characters and attributes; refresh() hands the changed rows to the
page's JavaScript, which draws them on a canvas. Keys arrive from the
page through push_key().
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import Any

# The page sets this to a function taking (row, runs) for each changed row,
# where runs is a list of (text, foreground colour, reverse) tuples.
draw_row: Callable[[int, list[tuple[str, int, bool]]], None] | None = None
# And this one to play a beep.
beep_hook: Callable[[], None] | None = None


class error(Exception):  # noqa: N801 - curses's own name
    pass


A_NORMAL = 0
A_COLOR = 0xFF00
A_REVERSE = 0x40000
A_BOLD = 0x200000
A_DIM = 0x100000
A_UNDERLINE = 0x20000

COLOR_BLACK, COLOR_RED, COLOR_GREEN, COLOR_YELLOW = 0, 1, 2, 3
COLOR_BLUE, COLOR_MAGENTA, COLOR_CYAN, COLOR_WHITE = 4, 5, 6, 7
COLORS = 256
COLOR_PAIRS = 256

KEY_DOWN, KEY_UP, KEY_LEFT, KEY_RIGHT = 258, 259, 260, 261
KEY_RESIZE = 410

_pairs: dict[int, int] = {}
_keys: deque[int] = deque()


def has_colors() -> bool:
    return True


def start_color() -> None:
    pass


def use_default_colors() -> None:
    pass


def init_pair(pair: int, fg: int, bg: int) -> None:
    _pairs[pair] = fg


def color_pair(pair: int) -> int:
    return (pair & 0xFF) << 8


def pair_number(attr: int) -> int:
    return (attr & A_COLOR) >> 8


def curs_set(visibility: int) -> int:
    return 0


def set_escdelay(ms: int) -> None:
    pass


def beep() -> None:
    if beep_hook:
        beep_hook()


def flash() -> None:
    pass


def flushinp() -> None:
    _keys.clear()


def push_key(code: int) -> None:
    """Called by the page for each key press."""
    if len(_keys) < 32:
        _keys.append(code)


def _foreground(attr: int) -> int:
    """The colour a cell is drawn in: a 256-colour index, bright if bold."""
    fg = _pairs.get(pair_number(attr), 7)
    if fg < 0:
        fg = 7
    if attr & A_BOLD and fg < 8:
        fg += 8
    return fg


class window:  # noqa: N801 - curses's own name
    def __init__(self, rows: int, cols: int) -> None:
        self.resize(rows, cols)

    def resize(self, rows: int, cols: int) -> None:
        self.rows, self.cols = rows, cols
        self._chars = [[" "] * cols for _ in range(rows)]
        self._attrs = [[0] * cols for _ in range(rows)]
        self._shown: list[list[tuple[str, int, bool]] | None] = [None] * rows

    def getmaxyx(self) -> tuple[int, int]:
        return self.rows, self.cols

    def nodelay(self, flag: bool) -> None:
        pass

    def keypad(self, flag: bool) -> None:
        pass

    def getch(self) -> int:
        return _keys.popleft() if _keys else -1

    def erase(self) -> None:
        for row in range(self.rows):
            self._chars[row] = [" "] * self.cols
            self._attrs[row] = [0] * self.cols

    def clear(self) -> None:
        self.erase()
        self._shown = [None] * self.rows

    def addstr(self, y: int, x: int, text: str, attr: int = 0) -> None:
        if not (0 <= y < self.rows and 0 <= x < self.cols):
            raise error("addstr out of range")
        chars, attrs = self._chars[y], self._attrs[y]
        for ch in text:
            if x >= self.cols:
                raise error("addstr past the edge")
            chars[x] = ch
            attrs[x] = attr
            x += 1

    def addch(self, y: int, x: int, ch: str, attr: int = 0) -> None:
        self.addstr(y, x, ch, attr)

    def refresh(self) -> None:
        if draw_row is None:
            return
        for y in range(self.rows):
            runs = self._runs(y)
            if runs != self._shown[y]:
                self._shown[y] = runs
                draw_row(y, runs)

    def _runs(self, y: int) -> list[tuple[str, int, bool]]:
        runs: list[tuple[str, int, bool]] = []
        chars, attrs = self._chars[y], self._attrs[y]
        start = 0
        for x in range(1, self.cols + 1):
            if x == self.cols or attrs[x] != attrs[start]:
                attr = attrs[start]
                runs.append(("".join(chars[start:x]), _foreground(attr), bool(attr & A_REVERSE)))
                start = x
        return runs

    def text(self) -> str:
        """The screen as plain text, for tests."""
        return "\n".join("".join(row) for row in self._chars)


def initscr() -> window:
    return window(40, 100)


def wrapper(func: Callable[..., Any], *args: Any) -> Any:
    return func(initscr(), *args)
