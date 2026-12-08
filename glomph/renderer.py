"""Curses-based terminal renderer.

Renders the maze, entities, score, and UI to a curses window.
Completely separated from game logic.
"""

from __future__ import annotations

import contextlib
import curses
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .cp437 import UDLR
from .cutscenes import STAGE_ROWS, Sprite
from .entities import Direction, GhostState
from .game import MAX_HERO_TICK, MIN_HERO_TICK, GamePhase, fruit_index
from .maze import DOOR, DOT, EMPTY, PELLET, WALL, ZAP_DOWN, ZAP_LEFT, ZAP_RIGHT, ZAP_TYPES, ZAP_UP, to_cp437

if TYPE_CHECKING:
    from .game import GameState
    from .tiles import Tileset

# ── Colours ─────────────────────────────────────────────────────────────
# Maze headers give colours as indexes into MyMan's 16-colour CGA-style
# palette (MyMan's src/myman.c pen_pal, components 0-1000).
PALETTE = [
    (0, 0, 0),  # 0 black
    (0, 0, 867),  # 1 blue
    (0, 718, 0),  # 2 green
    (0, 867, 867),  # 3 cyan
    (867, 589, 277),  # 4 brown
    (1000, 128, 589),  # 5 magenta
    (1000, 718, 277),  # 6 salmon
    (1000, 718, 589),  # 7 light yellow
    (400, 400, 400),  # 8 grey
    (128, 128, 867),  # 9 light blue
    (589, 1000, 0),  # 10 light green
    (0, 1000, 867),  # 11 light cyan
    (1000, 0, 0),  # 12 light red
    (980, 701, 847),  # 13 pink
    (1000, 1000, 0),  # 14 yellow
    (867, 867, 867),  # 15 light grey
]
# Fallback for 8-colour terminals: (curses colour, bold).
_BASIC = [
    (curses.COLOR_WHITE, False),
    (curses.COLOR_BLUE, False),
    (curses.COLOR_GREEN, False),
    (curses.COLOR_CYAN, False),
    (curses.COLOR_YELLOW, False),
    (curses.COLOR_MAGENTA, False),
    (curses.COLOR_RED, False),
    (curses.COLOR_WHITE, False),
    (curses.COLOR_WHITE, False),
    (curses.COLOR_BLUE, True),
    (curses.COLOR_GREEN, True),
    (curses.COLOR_CYAN, True),
    (curses.COLOR_RED, True),
    (curses.COLOR_MAGENTA, True),
    (curses.COLOR_YELLOW, True),
    (curses.COLOR_WHITE, True),
]
_PAIR_BASE = 20

WALL_DEFAULT = 9
DOT_DEFAULT = 7
HERO = 14
TEXT = 15
SCORE = 14
DOOR_COLOR = 13
FRIGHTENED = 9
FLASH = 15
EYES = 15
GAME_OVER = 12
FRUIT_SCORE = 13
GHOST_COLORS = [12, 13, 11, 6, 10, 5, 3, 4]  # red, pink, cyan, salmon, then extras
FRUIT_COLORS = [12, 6, 12, 6, 10, 14, 11, 15]

_bold: list[bool] = [False] * 16
_has_color = False

HERO_CHARS = {"left": "<", "right": ">", "up": "^", "down": "v", "none": "●"}
ZAP_CHARS = {ZAP_LEFT: "<", ZAP_RIGHT: ">", ZAP_UP: "^", ZAP_DOWN: "v"}
FRUIT_CHAR = "%"
BLOCK_CHARS = set("█▀▄▌▐░▒▓■")


def _nearest_xterm(rgb: tuple[int, int, int]) -> int:
    """Closest xterm-256 colour-cube or grey index for a 0-1000 RGB."""
    levels = [0, 95, 135, 175, 215, 255]
    r, g, b = (round(c * 255 / 1000) for c in rgb)

    def near(v: int) -> int:
        return min(range(6), key=lambda i: abs(levels[i] - v))

    ri, gi, bi = near(r), near(g), near(b)
    cube = 16 + 36 * ri + 6 * gi + bi
    cube_err = (levels[ri] - r) ** 2 + (levels[gi] - g) ** 2 + (levels[bi] - b) ** 2
    grey = min(range(24), key=lambda i: abs(8 + 10 * i - (r + g + b) // 3))
    gv = 8 + 10 * grey
    grey_err = (gv - r) ** 2 + (gv - g) ** 2 + (gv - b) ** 2
    return cube if cube_err <= grey_err else 232 + grey


def to_ascii(ch: str) -> str:
    """Plain ASCII form of a maze character (fullwidth letters included)."""
    code = to_cp437(ch)
    return chr(code) if 0x20 <= code < 0x7F else " "


def init_colors() -> None:
    """Set up one colour pair per palette entry."""
    global _has_color
    if not curses.has_colors():
        return
    curses.start_color()
    with contextlib.suppress(curses.error):
        curses.use_default_colors()
    rich = curses.COLORS >= 256
    for i in range(16):
        if rich:
            fg, _bold[i] = _nearest_xterm(PALETTE[i]), False
        else:
            fg, _bold[i] = _BASIC[i]
        if i == 0:
            fg = -1  # "black" walls would vanish on dark terminals
        curses.init_pair(_PAIR_BASE + i, fg, -1)
    _has_color = True


def color(index: int, *, use_color: bool = True) -> int:
    """Curses attribute for a palette index."""
    if not (_has_color and use_color):
        return curses.A_NORMAL
    index &= 0x0F
    return curses.color_pair(_PAIR_BASE + index) | (curses.A_BOLD if _bold[index] else 0)


# ── Layout ──────────────────────────────────────────────────────────────

# large and huge draw MyMan's tile and sprite files; small is two columns
# per cell, tiny one. auto picks large if the whole maze fits, then small.
SIZES = ("auto", "large", "huge", "small", "tiny")
HUD_ROWS = 3  # score line, gap, status line


@dataclass
class View:
    """Display settings that are not part of the game state."""

    size: str = "auto"  # small: two columns per cell; tiny: one
    use_color: bool = True
    overlay: str | None = None  # "help", "info" or "paused"
    best: int = 0
    sound_on: bool = True
    maze_name: str = ""
    level_count: int = 1
    credits: str = ""
    tilesets: dict[str, Tileset] = field(default_factory=dict)


def pick_size(view: View, maze_width: int, maze_height: int, max_x: int, max_y: int) -> str:
    """The size to draw at: a tileset name, "small" or "tiny"."""
    if view.size in view.tilesets:
        return view.size
    large = view.tilesets.get("large")
    if view.size == "auto" and large:
        tw, th = large.tiles.width, large.tiles.height
        if maze_width * tw <= max_x and maze_height * th + HUD_ROWS <= max_y:
            return "large"
    return "small" if cell_width(view, maze_width, maze_height, max_x, max_y) == 2 else "tiny"


def cell_width(view: View, maze_width: int, maze_height: int, max_x: int, max_y: int) -> int:
    if view.size == "tiny":
        return 1
    if view.size == "small":
        return 2
    return 2 if maze_width * 2 <= max_x and maze_height + HUD_ROWS <= max_y else 1


def _second_column(ch: str) -> str:
    """What fills the right half of a two-column wall cell."""
    right = UDLR[to_cp437(ch)] & 0x03
    if right == 2:
        return "═"
    if right == 1:
        return "─"
    return ch if ch in BLOCK_CHARS else " "


# ── Drawing ─────────────────────────────────────────────────────────────

HELP_LINES = [
    "Arrows / WASD / HJKL  move",
    "P or Esc   pause",
    "+ / -      game speed",
    "M          sound on/off",
    "C          colour on/off",
    "Z          cell size",
    "!          maze info",
    "?          this help",
    "Q          quit",
]


def render(stdscr: curses.window, state: GameState, view: View | None = None) -> None:
    """Render the complete game state to the terminal."""
    view = view or View()
    stdscr.erase()
    max_y, max_x = stdscr.getmaxyx()
    maze = state.maze
    size = pick_size(view, maze.width, maze.height, max_x, max_y)
    if size in view.tilesets and max_x >= 24 and max_y >= 10:
        _render_tiled(stdscr, state, view, view.tilesets[size], max_y, max_x)
        if view.overlay:
            _draw_overlay(stdscr, state, view, max_y, max_x)
        stdscr.refresh()
        return
    cw = cell_width(view, maze.width, maze.height, max_x, max_y)
    width = maze.width * cw

    if max_y < maze.height + HUD_ROWS or max_x < width:
        _put(stdscr, 0, 0, f"Terminal too small ({max_x}x{max_y}). Need {width}x{maze.height + HUD_ROWS}.", 0)
        stdscr.refresh()
        return

    def pal(i: int) -> int:
        return color(i, use_color=view.use_color)

    offset_y = (max_y - maze.height - HUD_ROWS) // 2
    offset_x = (max_x - width) // 2
    maze_y = offset_y + 2

    def cell(row: int, col: int, text: str, attr: int) -> None:
        _put(stdscr, maze_y + row, offset_x + col * cw, text, attr)

    meta = maze.metadata
    wall_attr = pal(meta.mortar_color or meta.wall_color or WALL_DEFAULT)
    dot_attr = pal(meta.dot_color or DOT_DEFAULT)
    pellet_attr = pal(meta.pellet_color or meta.dot_color or DOT_DEFAULT) | curses.A_BOLD
    pad = " " * (cw - 1)

    # Score line
    lives = HERO_CHARS["left"] * min(state.lives, 8)
    hud = f" SCORE {state.score:>6}  HI {max(view.best, state.score):>6}  LV {state.level:<3} {lives}"
    _put(stdscr, offset_y, offset_x, hud[:width].ljust(width), pal(SCORE))

    # Maze
    for row in range(maze.height):
        for col in range(maze.width):
            ch = maze.char_at(row, col)
            kind = maze.at(row, col)
            if kind == WALL:
                # Blocking cells keep their own character: wall pieces,
                # but also the digits and filler some mazes decorate with.
                glyph = ch if ch.isprintable() else " "
                cell(row, col, glyph + (_second_column(ch) if cw == 2 else ""), wall_attr)
            elif kind == DOT:
                cell(row, col, "·" + pad, dot_attr)
            elif kind == PELLET:
                cell(row, col, "●" + pad, pellet_attr)
            elif kind == DOOR:
                cell(row, col, "─" * cw, pal(DOOR_COLOR))
            elif kind in ZAP_TYPES:
                cell(row, col, ZAP_CHARS[kind] + pad, pal(TEXT))
            elif kind == EMPTY and (ch == "!" or "A" <= to_ascii(ch) <= "Z"):
                cell(row, col, to_ascii(ch) + pad, pal(TEXT))

    # Bonus fruit, or the points it scored
    fr, fc = state.fruit_cell
    if state.fruit_timer > 0:
        cell(fr, fc, FRUIT_CHAR, pal(FRUIT_COLORS[fruit_index(state.level)]) | curses.A_BOLD)
    elif state.fruit_score_timer > 0:
        text = str(state.fruit_points)
        x = max(0, min(width - len(text), fc * cw - len(text) // 2))
        _put(stdscr, maze_y + fr, offset_x + x, text, pal(FRUIT_SCORE))

    # Ghosts
    for ghost in state.ghosts:
        base = pal(GHOST_COLORS[ghost.color_index % len(GHOST_COLORS)])
        if ghost.state == GhostState.FRIGHTENED:
            flashing = ghost.frightened_timer < 8 and ghost.frightened_timer % 2 == 0
            cell(ghost.row, ghost.col, "ω", pal(FLASH if flashing else FRIGHTENED) | curses.A_BOLD)
        elif ghost.state == GhostState.EYES:
            cell(ghost.row, ghost.col, '"', pal(EYES))
        elif ghost.state == GhostState.SCATTER:
            cell(ghost.row, ghost.col, "Ω", base)
        else:
            cell(ghost.row, ghost.col, "Ω", base | curses.A_BOLD)

    # Hero
    if state.phase == GamePhase.DYING:
        cell(state.hero.row, state.hero.col, "X", pal(HERO) | curses.A_BOLD)
    elif state.hero.alive:
        glyph = HERO_CHARS.get(state.hero.direction.name.lower(), "●")
        cell(state.hero.row, state.hero.col, glyph, pal(HERO) | curses.A_BOLD)

    # Messages in the maze
    message = {
        GamePhase.READY: (meta.ready_text, HERO),
        GamePhase.GAME_OVER: (meta.gameover_text, GAME_OVER),
        GamePhase.WON: ("LEVEL COMPLETE!", HERO),
    }.get(state.phase)
    if message:
        text, colour = message
        row = meta.msg_row or maze.height // 2
        _put(stdscr, maze_y + row, offset_x + max(0, (width - len(text)) // 2), text, pal(colour) | curses.A_BOLD)

    # Status line
    bottom_y = maze_y + maze.height + 1
    speed_pct = round((MAX_HERO_TICK - state.speed.hero_tick) / (MAX_HERO_TICK - MIN_HERO_TICK) * 100)
    sound = "" if view.sound_on else "  MUTE"
    status = f" DOTS {state.dots_eaten}/{state.total_dots}  SPD {speed_pct}%{sound}  ?=Help "
    _put(stdscr, bottom_y, offset_x, status[:width].ljust(width), pal(TEXT))

    if view.overlay:
        _draw_overlay(stdscr, state, view, max_y, max_x)

    stdscr.refresh()


def _cell_colour(kind: str, maze_attrs: tuple[int, int, int], text: int, door: int) -> int:
    wall, dot, pellet = maze_attrs
    if kind == WALL:
        return wall
    if kind == DOT:
        return dot
    if kind == PELLET:
        return pellet
    if kind == DOOR:
        return door
    return text


def _scroll(focus: int, view_size: int, total: int) -> int:
    """First pixel of a window of view_size that keeps focus centred."""
    if total <= view_size:
        return 0
    return max(0, min(total - view_size, focus - view_size // 2))


def _render_tiled(
    stdscr: curses.window, state: GameState, view: View, tileset: Tileset, max_y: int, max_x: int
) -> None:
    """Draw with MyMan's tiles and sprites, scrolling if the maze is bigger than the screen."""
    from .tiles import CLEAR, fruit_sprite, ghost_sprite, hero_sprite

    maze = state.maze
    tiles, sprites = tileset.tiles, tileset.sprites
    tw, th = tiles.width, tiles.height
    full_w, full_h = maze.width * tw, maze.height * th
    view_w, view_h = min(full_w, max_x), min(full_h, max_y - 2)
    hero = state.hero
    left = _scroll(hero.col * tw + tw // 2, view_w, full_w)
    top = _scroll(hero.row * th + th // 2, view_h, full_h)
    screen_x = (max_x - view_w) // 2
    screen_y = 1 + (max_y - 2 - view_h) // 2

    def pal(i: int) -> int:
        return color(i, use_color=view.use_color)

    meta = maze.metadata
    attrs = (
        pal(meta.mortar_color or meta.wall_color or WALL_DEFAULT),
        pal(meta.dot_color or DOT_DEFAULT),
        pal(meta.pellet_color or meta.dot_color or DOT_DEFAULT) | curses.A_BOLD,
    )
    text_attr, door_attr = pal(TEXT), pal(DOOR_COLOR)

    # Off-screen buffer of characters and attributes, one per screen cell.
    chars = [[" "] * view_w for _ in range(view_h)]
    cattr = [[0] * view_w for _ in range(view_h)]

    def stamp(px: int, py: int, rows: list[str], attr: int, transparent: bool) -> None:
        for dy, line in enumerate(rows):
            y = py + dy - top
            if not 0 <= y < view_h:
                continue
            for dx, ch in enumerate(line):
                x = px + dx - left
                if 0 <= x < view_w and not (transparent and ch == CLEAR):
                    chars[y][x] = " " if ch == CLEAR else ch
                    cattr[y][x] = attr

    for row in range(top // th, min(maze.height, (top + view_h) // th + 1)):
        for col in range(left // tw, min(maze.width, (left + view_w) // tw + 1)):
            ch = maze.char_at(row, col)
            glyph = tiles.glyph(to_cp437(ch))
            stamp(col * tw, row * th, glyph, _cell_colour(maze.at(row, col), attrs, text_attr, door_attr), False)

    def sprite(row: int, col: int, index: int, attr: int) -> None:
        x = col * tw + tw // 2 - sprites.width // 2
        y = row * th + th // 2 - sprites.height // 2
        stamp(x, y, sprites.glyph(index), attr, True)

    frame = state.tick_number
    fr, fc = state.fruit_cell
    if state.fruit_timer > 0:
        fruit = fruit_index(state.level)
        sprite(fr, fc, fruit_sprite(fruit), pal(sprites.colors.get(fruit_sprite(fruit), FRUIT_COLORS[fruit])))
    elif state.fruit_score_timer > 0:
        stamp(fc * tw + tw // 2 - 2, fr * th + th // 2, [str(state.fruit_points)], pal(FRUIT_SCORE), False)

    for ghost in state.ghosts:
        flashing = ghost.state == GhostState.FRIGHTENED and ghost.frightened_timer < 8 and frame % 2 == 0
        index = ghost_sprite(ghost.state, ghost.direction, frame // 2, flashing)
        if ghost.state == GhostState.FRIGHTENED:
            sprite(ghost.row, ghost.col, index, pal(FLASH if flashing else FRIGHTENED) | curses.A_BOLD)
        elif ghost.state == GhostState.EYES:
            sprite(ghost.row, ghost.col, index, pal(EYES))
        else:
            # MyMan draws a ghost as its body with the eyes sprite on top.
            body = pal(GHOST_COLORS[ghost.color_index % len(GHOST_COLORS)]) | curses.A_BOLD
            sprite(ghost.row, ghost.col, index, body)
            sprite(ghost.row, ghost.col, ghost_sprite(GhostState.EYES, ghost.direction, 0, False), pal(EYES))

    moving = hero.direction != Direction.NONE and state.phase == GamePhase.PLAYING
    hero_index = hero_sprite(hero.direction, frame if moving else 1)
    if state.phase == GamePhase.DYING:
        sprite(hero.row, hero.col, hero_index, pal(GAME_OVER if frame % 2 else HERO) | curses.A_BOLD)
    elif hero.alive:
        sprite(hero.row, hero.col, hero_index, pal(HERO) | curses.A_BOLD)

    message = {
        GamePhase.READY: (meta.ready_text, HERO),
        GamePhase.GAME_OVER: (meta.gameover_text, GAME_OVER),
        GamePhase.WON: ("LEVEL COMPLETE!", HERO),
    }.get(state.phase)
    if message:
        text, colour = message
        y = (meta.msg_row or maze.height // 2) * th + th // 2
        stamp(left + max(0, (view_w - len(text)) // 2), y, [text], pal(colour) | curses.A_BOLD, False)

    for y in range(view_h):
        x = 0
        while x < view_w:
            end = x
            while end < view_w and cattr[y][end] == cattr[y][x]:
                end += 1
            _put(stdscr, screen_y + y, screen_x + x, "".join(chars[y][x:end]), cattr[y][x])
            x = end

    lives = HERO_CHARS["left"] * min(state.lives, 8)
    hud = f" SCORE {state.score:>6}  HI {max(view.best, state.score):>6}  LV {state.level:<3} {lives}"
    _put(stdscr, screen_y - 1, screen_x, hud[:view_w].ljust(view_w), pal(SCORE))
    speed_pct = round((MAX_HERO_TICK - state.speed.hero_tick) / (MAX_HERO_TICK - MIN_HERO_TICK) * 100)
    sound = "" if view.sound_on else "  MUTE"
    status = f" DOTS {state.dots_eaten}/{state.total_dots}  SPD {speed_pct}%{sound}  ?=Help "
    _put(stdscr, screen_y + view_h, screen_x, status[:view_w].ljust(view_w), pal(TEXT))


def overlay_lines(state: GameState, view: View) -> list[str]:
    if view.overlay == "help":
        return ["KEYS", "", *HELP_LINES, "", "Any key to return"]
    if view.overlay == "info":
        meta = state.maze.metadata
        about = meta.about or "(no description)"
        lines = ["MAZE", "", f"{view.maze_name}  ({state.maze.width}x{state.maze.height})"]
        lines += [f"Maze {state.maze_index + 1} of {view.level_count}, level {state.level}", ""]
        lines += _wrap(about, 44)
        if view.credits:
            lines += ["", *_wrap(view.credits, 44)]
        return [*lines, "", "Any key to return"]
    return [" PAUSED ", "", "P to resume, Q to quit"]


def _draw_overlay(stdscr: curses.window, state: GameState, view: View, max_y: int, max_x: int) -> None:
    lines = overlay_lines(state, view)
    inner = min(max(len(line) for line in lines) + 2, max_x - 2)
    top = max(0, (max_y - len(lines) - 2) // 2)
    left = max(0, (max_x - inner - 2) // 2)
    attr = color(TEXT, use_color=view.use_color) | curses.A_REVERSE
    _put(stdscr, top, left, " " * (inner + 2), attr)
    for i, line in enumerate(lines, start=1):
        _put(stdscr, top + i, left, " " + line[:inner].center(inner) + " ", attr)
    _put(stdscr, top + len(lines) + 1, left, " " * (inner + 2), attr)


def _wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return lines


def _put(stdscr: curses.window, y: int, x: int, text: str, attr: int) -> None:
    """Draw text, ignoring anything that falls off the screen."""
    with contextlib.suppress(curses.error):
        stdscr.addstr(y, x, text, attr)


# ── Title screen and cutscenes ──────────────────────────────────────────

_FONT = {
    "G": ["▄▀▀▀ ", "█ ▀█ ", "▀▀▀▀ "],
    "L": ["█    ", "█    ", "▀▀▀▀ "],
    "O": ["▄▀▀▄ ", "█  █ ", " ▀▀  "],
    "M": ["█▄ ▄█ ", "█ ▀ █ ", "▀   ▀ "],
    "P": ["█▀▀▄ ", "█▀▀  ", "▀    "],
    "H": ["█  █ ", "█▀▀█ ", "▀  ▀ "],
    "A": ["▄▀▀▄ ", "█▀▀█ ", "▀  ▀ "],
    "Z": ["▀▀▀█ ", " ▄▀  ", "▀▀▀▀ "],
    "E": ["█▀▀▀ ", "█▀▀  ", "▀▀▀▀ "],
    " ": ["   ", "   ", "   "],
}


def banner(text: str) -> list[str]:
    """Three rows of block letters (only the letters the title needs)."""
    return ["".join(_FONT[ch][row] for ch in text).rstrip() for row in range(3)]


def render_title(stdscr: curses.window, view: View, frame: int, about: str) -> None:
    """Title screen: banner, a little parade, the maze and how to start."""
    stdscr.erase()
    max_y, max_x = stdscr.getmaxyx()

    def pal(i: int) -> int:
        return color(i, use_color=view.use_color)

    def centre(row: int, text: str, attr: int) -> None:
        _put(stdscr, row, max(0, (max_x - len(text)) // 2), text[:max_x], attr)

    top = max(0, (max_y - 16) // 2)
    for i, line in enumerate(banner("GLOMPH MAZE")):
        centre(top + i, line, pal(HERO) | curses.A_BOLD)

    # Parade: the hero leads the ghosts back and forth beneath the title.
    span = max(10, min(max_x, 60) - 16)
    pos = frame % (2 * span)
    x = pos if pos < span else 2 * span - pos
    going_right = pos < span
    left = (max_x - span - 16) // 2
    row = top + 5
    hero_x = left + x + (15 if going_right else 0)
    _put(stdscr, row, hero_x, ">" if going_right else "<", pal(HERO) | curses.A_BOLD)
    for i in range(4):
        gx = hero_x - 3 * (i + 1) if going_right else hero_x + 3 * (i + 1)
        _put(stdscr, row - (frame // 2 + i) % 2, gx, "Ω", pal(GHOST_COLORS[i]) | curses.A_BOLD)

    centre(top + 8, f"Maze: {view.maze_name}", pal(TEXT))
    if about:
        centre(top + 9, about[: max_x - 4], pal(8))
    centre(top + 10, f"High score: {view.best}", pal(SCORE))
    if (frame // 5) % 2 == 0:
        centre(top + 12, "Press any key to play", pal(TEXT) | curses.A_BOLD)
    centre(top + 13, "Q to quit   ? for keys", pal(TEXT))
    centre(top + 15, view.credits[: max_x - 2], pal(8))
    stdscr.refresh()


def render_cutscene(stdscr: curses.window, view: View, title: str, sprites: list[Sprite]) -> None:
    """Draw one cutscene frame on a framed stage in the middle of the screen."""
    stdscr.erase()
    max_y, max_x = stdscr.getmaxyx()
    width = stage_width(max_x)
    top = max(0, (max_y - STAGE_ROWS - 4) // 2)
    left = max(0, (max_x - width) // 2)

    def pal(i: int) -> int:
        return color(i, use_color=view.use_color)

    _put(stdscr, top, left, f" {title} ".center(width, "─"), pal(WALL_DEFAULT))
    for sp in sprites:
        for i, ch in enumerate(sp.text):
            if 0 <= sp.row < STAGE_ROWS and 0 <= sp.col + i < width:
                _put(stdscr, top + 1 + sp.row, left + sp.col + i, ch, pal(sp.color) | curses.A_BOLD)
    _put(stdscr, top + STAGE_ROWS + 1, left, "─" * width, pal(WALL_DEFAULT))
    hint = "any key to skip"
    _put(stdscr, top + STAGE_ROWS + 2, left + width - len(hint), hint, pal(8))
    stdscr.refresh()


def stage_width(max_x: int) -> int:
    return max(20, min(max_x - 2, 60))
