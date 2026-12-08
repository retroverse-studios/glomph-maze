"""Maze loading and representation.

Parses the text maze format used by MyMan/Glomph, following MyMan's C engine
(its src/maze_io.c and include/utils.h) so every maze reads as it did there:

- The header is `LEVELS WIDTHxHEIGHT[~FLAGS] KEY=VALUE ...`. A backslash
  at the end of a line continues the header onto the next line.
- The grid follows as a stream of characters. Line breaks are ignored;
  each row is simply the next WIDTH characters.
- Each character is converted to its CP437 code, and that code decides
  what the cell is. Anything that is not explicitly open floor blocks
  movement, which is how decorative text and filler around a maze stay
  out of play.
- Position keys such as RHERO may hold a comma-separated list with one
  value per level. Level N uses entry N modulo the list length.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .cp437 import FULLWIDTH, HALFWIDTH

# Maze cell types
WALL = "wall"
DOT = "dot"
PELLET = "pellet"
EMPTY = "empty"
DOOR = "door"
TUNNEL = "tunnel"
# Zap cells teleport the hero to the matching opposite zap in the same
# row or column when left in the direction they point.
ZAP_LEFT = "zap_left"
ZAP_RIGHT = "zap_right"
ZAP_UP = "zap_up"
ZAP_DOWN = "zap_down"

ZAP_TYPES = (ZAP_LEFT, ZAP_RIGHT, ZAP_UP, ZAP_DOWN)

MAX_LEVELS = 100
MAX_SIDE = 512
MAX_GHOSTS = 16

_LINE_BREAKS = "\r\n\v\f\x85  "


def _build_cp437_lookup() -> dict[int, int]:
    """Unicode code point -> CP437 code, in the C engine's search order."""
    lookup: dict[int, int] = {}
    for code, uni in enumerate(HALFWIDTH):
        lookup.setdefault(uni, code)
    # The fullwidth table is searched from 0x20 upward, then 0x00-0x1F.
    for code in list(range(0x20, 0x100)) + list(range(0x20)):
        lookup.setdefault(FULLWIDTH[code], code)
    return lookup


_CP437 = _build_cp437_lookup()


def to_cp437(ch: str) -> int:
    """Convert one character to its CP437 code (unknown -> space)."""
    u = ord(ch)
    if u < 0x80:
        return u
    code = _CP437.get(u)
    if code is not None:
        return code
    if 0xFF01 <= u <= 0xFF5F:  # fullwidth ASCII
        return u - 0xFF00 + 0x20
    return 0x20


def _classify_code(c: int) -> str:
    """Classify a CP437 code into a cell type (ISOPEN & co. in utils.h)."""
    if c in (249, ord(".")):
        return DOT
    if c in (254, ord("o")):
        return PELLET
    if c in (ord("<"), 174):
        return ZAP_LEFT
    if c in (ord(">"), 175):
        return ZAP_RIGHT
    if c == ord("^"):
        return ZAP_UP
    if c == ord("v"):
        return ZAP_DOWN
    if c in (ord("="), ord(":"), 240, 255):
        return DOOR
    if c == ord("~"):
        return TUNNEL
    if c in (ord(" "), ord("!"), ord("l")) or ord("A") <= c <= ord("Z"):
        return EMPTY
    return WALL


@cache
def _classify_char(ch: str) -> str:
    """Classify a maze character into a cell type."""
    return _classify_code(to_cp437(ch))


@dataclass
class MazeMetadata:
    """Header metadata, resolved for one level.

    Rows and columns are in cells; a value of N.5 means the middle of
    cell N, so `int()` gives the cell.
    """

    about: str = ""
    ready_text: str = "READY!"
    gameover_text: str = "GAME OVER"
    hero_row: float = 0.0
    hero_col: float = 0.0
    ghost_row: float = 0.0
    ghost_col: float = 0.0
    ghost_row_offset: float = 0.0
    ghost_col_offset: float = 0.0
    fruit_row: float = 0.0
    fruit_col: float = 0.0
    msg_row: int = 0
    msg_col: int = 0
    ghosts: int = 4
    # File-wide level sequencing, from the header's ~FLAGS and FLIP_TO.
    # Bit 0 of flags: change maze only after "intermission" levels rather
    # than every level. Bit 1: stay on the last maze once it is reached.
    flags: int = 0
    flip_to: int = 0
    # Colours as CGA palette indexes 0-15 (0 = use the default).
    wall_color: int = 0
    mortar_color: int = 9
    dot_color: int = 7
    pellet_color: int = 0
    pellets: int = 0  # power pellets in this level


@dataclass
class Maze:
    """A single maze level."""

    width: int
    height: int
    grid: list[list[str]]  # Raw character grid
    cell_types: list[list[str]]  # Classified cell types
    dot_count: int = 0
    metadata: MazeMetadata = field(default_factory=MazeMetadata)

    def at(self, row: int, col: int) -> str:
        """Get cell type at position.

        Both axes wrap, as in the C engine: walking off one edge enters
        the opposite edge, provided the cell there is open. Mazes use
        this for side tunnels and, less often, vertical ones.
        """
        return self.cell_types[row % self.height][col % self.width]

    def char_at(self, row: int, col: int) -> str:
        """Get display character at position."""
        return self.grid[row % self.height][col % self.width]

    def is_passable(self, row: int, col: int, *, ghost: bool = False) -> bool:
        """Check if a cell can be walked through.

        The ghost-house door is passable only to ghosts.
        """
        cell = self.at(row, col)
        if cell == WALL:
            return False
        return not (cell == DOOR and not ghost)

    def is_wall(self, row: int, col: int) -> bool:
        return self.at(row, col) == WALL

    def nearest_passable(self, row: int, col: int, *, ghost: bool = False) -> tuple[int, int]:
        """Closest passable cell to (row, col); the cell itself if none exists.

        Header positions can sit on the line between two cells or, in a
        few shipped levels, inside a wall. This snaps them into play.
        """
        row = min(max(row, 0), self.height - 1)
        col = min(max(col, 0), self.width - 1)
        if self.is_passable(row, col, ghost=ghost):
            return row, col
        best = (row, col)
        best_dist = -1
        for r in range(self.height):
            for c in range(self.width):
                if self.is_passable(r, c, ghost=ghost):
                    dist = (r - row) ** 2 + (c - col) ** 2
                    if best_dist < 0 or dist < best_dist:
                        best, best_dist = (r, c), dist
        return best

    def zap_exit(self, row: int, col: int, dr: int, dc: int) -> tuple[int, int] | None:
        """Where the hero lands when leaving the zap at (row, col).

        Returns None unless the cell is a zap pointing along (dr, dc) and
        a matching opposite zap exists further along that row or column
        (wrapping around the edge).
        """
        pairs = {
            (0, -1): (ZAP_LEFT, ZAP_RIGHT),
            (0, 1): (ZAP_RIGHT, ZAP_LEFT),
            (-1, 0): (ZAP_UP, ZAP_DOWN),
            (1, 0): (ZAP_DOWN, ZAP_UP),
        }
        pair = pairs.get((dr, dc))
        if pair is None:
            return None
        here, partner = pair
        if self.at(row, col) != here:
            return None
        span = self.width if dc else self.height
        for step in range(1, span):
            r = (row + dr * step) % self.height
            c = (col + dc * step) % self.width
            if self.cell_types[r][c] == partner:
                return r, c
        return None

    def remove_dot(self, row: int, col: int) -> str | None:
        """Remove and return dot/pellet at position, or None."""
        row %= self.height
        col %= self.width
        cell = self.cell_types[row][col]
        if cell in (DOT, PELLET):
            self.cell_types[row][col] = EMPTY
            self.grid[row][col] = " "
            self.dot_count -= 1
            return cell
        return None


# ── Header parsing ──────────────────────────────────────────────────────

_TEXT_KEYS = {"ABOUT": "about", "READY": "ready_text", "GAMEOVER": "gameover_text"}
_LIST_KEYS = (
    "RHERO",
    "CHERO",
    "RGHOST",
    "CGHOST",
    "ROGHOST",
    "COGHOST",
    "RFRUIT",
    "CFRUIT",
    "RMSG",
    "CMSG",
    "GHOSTS",
    "FLIP_TO",
)
_COLOR_KEYS = {
    "WALL_COLORS": "wall_color",
    "MORTAR_COLORS": "mortar_color",
    "DOT_COLORS": "dot_color",
    "PELLET_COLORS": "pellet_color",
}

_WORD_RE = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S*)')
_ESCAPE_RE = re.compile(r"\\(x[0-9A-Fa-f]{1,2}|.)", re.S)


def _split_header(text: str) -> tuple[str, str]:
    """Split file text into the header (continuations joined) and the body."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt in "\r\n\v\f":
                # Backslash-newline: the header continues on the next line.
                i += 2
                if nxt == "\r" and i < n and text[i] == "\n":
                    i += 1
                continue
            out.append(c + nxt)
            i += 2
            continue
        if c in _LINE_BREAKS:
            break
        out.append(c)
        i += 1
    return "".join(out), text[i:]


def _unescape(value: str) -> str:
    def repl(m: re.Match[str]) -> str:
        esc = m.group(1)
        if esc[0] == "x" and len(esc) > 1:
            return chr(int(esc[1:], 16))
        return esc

    return _ESCAPE_RE.sub(repl, value)


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return _unescape(value[1:-1])
    return value


@dataclass
class _Header:
    """Raw header values for a whole file, before per-level resolution."""

    text: dict[str, str] = field(default_factory=dict)
    lists: dict[str, list[float]] = field(default_factory=dict)

    def pick(self, key: str, level: int, default: float) -> float:
        values = self.lists.get(key)
        return values[level % len(values)] if values else default


def _parse_header_args(header_rest: str) -> _Header:
    """Parse the KEY=VALUE words that follow the dimensions."""
    parsed = _Header()
    for match in _WORD_RE.finditer(header_rest):
        key, value = match.group(1).upper(), _unquote(match.group(2))
        if key in _TEXT_KEYS or key in _COLOR_KEYS:
            parsed.text[key] = value
        elif key in _LIST_KEYS:
            try:
                numbers = [float(part) for part in re.split(r"[,\s]+", value.strip()) if part]
            except ValueError:
                raise ValueError(f"Invalid maze header: {key}={value!r} is not a list of numbers") from None
            if numbers:
                parsed.lists[key] = numbers
    return parsed


def _level_metadata(header: _Header, level: int, width: int, height: int) -> MazeMetadata:
    """Resolve header values for one level, with the C engine's defaults."""
    meta = MazeMetadata()
    for key, attr in _TEXT_KEYS.items():
        if key in header.text:
            setattr(meta, attr, header.text[key])

    meta.hero_col = header.pick("CHERO", level, width * 0.5)
    meta.hero_row = header.pick("RHERO", level, 23.5)
    meta.fruit_row = header.pick("RFRUIT", level, 17.5)
    meta.fruit_col = header.pick("CFRUIT", level, meta.hero_col)
    meta.ghost_row = header.pick("RGHOST", level, meta.fruit_row - 3.0)
    meta.ghost_col = header.pick("CGHOST", level, meta.hero_col)
    meta.ghost_row_offset = header.pick("ROGHOST", level, 3.0)
    meta.ghost_col_offset = header.pick("COGHOST", level, 2.0)
    msg_row = int(header.pick("RMSG", level, 17))
    meta.msg_row = msg_row if 0 <= msg_row < height else height // 2
    meta.msg_col = int(header.pick("CMSG", level, 9))
    meta.ghosts = max(1, min(MAX_GHOSTS, int(header.pick("GHOSTS", level, 4))))
    meta.flip_to = int(header.pick("FLIP_TO", 0, 0))
    for key, attr in _COLOR_KEYS.items():
        codes = header.text.get(key)
        if codes:
            setattr(meta, attr, ord(codes[level % len(codes)]) & 0x0F)
    return meta


# ── Loading ─────────────────────────────────────────────────────────────


def load_maze(path: Path) -> list[Maze]:
    """Load maze levels from a file.

    Returns a list of Maze objects (one per level in the file).
    """
    # Undecodable bytes become U+FFFD, which reads as a blank cell, as in C.
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    header, body = _split_header(text)

    header_match = re.match(r"\s*(\d+)\s+(\d+)[xX](\d+)(?:~(\d+))?(.*)", header, re.S)
    if not header_match:
        raise ValueError(f"Invalid maze header: {header[:80]}")

    num_levels = int(header_match.group(1))
    width = int(header_match.group(2))
    height = int(header_match.group(3))

    if not (1 <= num_levels <= MAX_LEVELS and 1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE):
        raise ValueError(f"Maze dimensions too large or invalid: {num_levels} levels of {width}x{height}")

    flags = int(header_match.group(4) or 0)
    args = _parse_header_args(header_match.group(5))

    # The grid is a stream of cells; line breaks carry no meaning.
    cells = [ch for ch in body if ch not in _LINE_BREAKS]
    needed = num_levels * width * height
    if len(cells) < needed:
        raise ValueError(
            f"Truncated maze file: expected {num_levels} levels of {width}x{height} "
            f"({needed} cells) but found {len(cells)} in {path}"
        )

    mazes: list[Maze] = []
    pos = 0
    for level in range(num_levels):
        grid: list[list[str]] = []
        cell_types: list[list[str]] = []
        dot_count = 0

        for _row in range(height):
            row_chars = cells[pos : pos + width]
            pos += width
            row_types = [_classify_char(ch) for ch in row_chars]
            dot_count += sum(1 for ct in row_types if ct in (DOT, PELLET))
            grid.append(row_chars)
            cell_types.append(row_types)

        meta = _level_metadata(args, level, width, height)
        meta.flags = flags
        meta.pellets = sum(row.count(PELLET) for row in cell_types)

        maze = Maze(
            width=width,
            height=height,
            grid=grid,
            cell_types=cell_types,
            dot_count=dot_count,
            metadata=meta,
        )
        # Safety net for mazes with no (or a wrong) hero position: start
        # on the nearest cell the hero can actually stand on.
        hero_r, hero_c = int(meta.hero_row), int(meta.hero_col)
        if not (0 <= hero_r < height and 0 <= hero_c < width and maze.is_passable(hero_r, hero_c)):
            spot = maze.nearest_passable(hero_r, hero_c)
            meta.hero_row, meta.hero_col = float(spot[0]), float(spot[1])
        mazes.append(maze)

    return mazes


def find_mazes(assets_dir: Path) -> list[Path]:
    """Find all .txt maze files in an assets directory."""
    maze_dir = assets_dir / "mazes"
    if not maze_dir.exists():
        return []
    return sorted(p for p in maze_dir.glob("*.txt") if p.stat().st_size > 0 and not p.name.startswith("._"))
