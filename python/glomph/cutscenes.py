"""Cutscenes shown between levels, with Glomph Maze's own gags.

MyMan, like the arcade game, played a short scene after levels 2, 5, 9,
13 and so on. These scenes are original to Glomph Maze: the cast is the
same (the hero, the ghosts, dots), the jokes are new.

A scene is a pure function of the frame number, returning what to draw
on a small stage, so scenes can be tested without a terminal. The
stage is STAGE_ROWS rows by the given width; the game plays it at
FPS frames a second, and any key skips it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

FPS = 10
STAGE_ROWS = 7
FLOOR = 4  # the row the characters walk along

# Palette indexes (see renderer.PALETTE)
HERO_COLOR = 14
GHOST_COLORS = [12, 13, 11, 6]
SCARED = 9
EYES = 15
TEXT = 15
DOT_COLOR = 7
NOTE = 10
BAG = 14


@dataclass(frozen=True)
class Sprite:
    row: int
    col: int
    text: str
    color: int


@dataclass(frozen=True)
class Scene:
    title: str
    frames: int
    draw: Callable[[int, int], list[Sprite]]  # (frame, stage width) -> sprites


def _at(frame: int, start: int, end: int, a: float, b: float) -> int:
    """Linear move from a to b between two frames, holding at either end."""
    if frame <= start:
        return round(a)
    if frame >= end:
        return round(b)
    return round(a + (b - a) * (frame - start) / (end - start))


def _say(row: int, col: int, text: str) -> Sprite:
    """A speech line centred over a character."""
    return Sprite(row, col - len(text) // 2, text, TEXT)


# ── Scene 1: "Boo!" ─────────────────────────────────────────────────────
# A ghost sneaks up and shouts BOO. The hero is unimpressed, shouts back,
# and the ghost is scared clean out of its body: only the eyes run away.


def _boo(frame: int, width: int) -> list[Sprite]:
    mid = width // 2
    hero_x = _at(frame, 0, 20, -2, mid - 6)
    out: list[Sprite] = []
    if frame < 66:
        ghost_x = _at(frame, 8, 30, width + 1, mid + 4)
        out.append(Sprite(FLOOR, ghost_x, "Ω", GHOST_COLORS[0]))
    else:
        eyes_x = _at(frame, 66, 80, mid + 4, width + 2)
        out.append(Sprite(FLOOR, eyes_x, '"', EYES))
    hero_glyph = ">" if frame < 58 else "<" if frame < 62 else ">"
    out.append(Sprite(FLOOR, hero_x, hero_glyph, HERO_COLOR))
    if 32 <= frame < 44:
        out.append(_say(FLOOR - 2, mid + 4, "BOO!"))
    if 46 <= frame < 56:
        out.append(_say(FLOOR - 2, hero_x, "..."))
    if 60 <= frame < 68:
        out.append(_say(FLOOR - 2, hero_x, "BOO!"))
    if 68 <= frame < 74:
        out.append(Sprite(FLOOR, mid + 4, "*", TEXT))  # where the ghost was
    if frame >= 82:
        out.append(_say(FLOOR - 2, hero_x, "Works every time."))
    return out


# ── Scene 2: "Conga" ────────────────────────────────────────────────────
# The ghosts dance a conga line across the stage. The hero tags on the
# end. One by one the ghosts notice who is behind them, turn blue and
# bolt, leaving the hero dancing alone.


def _conga(frame: int, width: int) -> list[Sprite]:
    out: list[Sprite] = []
    lead = _at(frame, 0, 70, -2, width * 3 // 4)
    bob = (frame // 3) % 2
    notice = 44  # the back ghost looks round
    for i in range(4):
        x = lead - 3 * i
        row = FLOOR - ((bob + i) % 2)
        if frame < notice + 6 * (3 - i):
            out.append(Sprite(row, x, "Ω", GHOST_COLORS[i]))
        else:
            # Spotted the hero: flee, alternate ghosts up and down off stage.
            t = frame - (notice + 6 * (3 - i))
            flee_row = row - t if i % 2 else row + t
            if 0 <= flee_row < STAGE_ROWS:
                out.append(Sprite(flee_row, x, "ω", SCARED))
    # The hero runs in from the left, then keeps step behind the last ghost.
    hero_x = min(lead - 12, _at(frame, 10, 34, -4, width))
    out.append(Sprite(FLOOR - bob, hero_x, ">", HERO_COLOR))
    for n in range(3):
        if (frame + n * 4) % 12 < 8:
            out.append(Sprite(1, (frame * 2 + n * 17) % max(1, width), "♪", NOTE))
    if notice <= frame < notice + 6:
        out.append(_say(FLOOR - 2, lead - 9, "?"))
    if frame >= 86:
        out.append(_say(FLOOR - 2, hero_x, "Was it something I ate?"))
    return out


# ── Scene 3: "Dot Thief" ────────────────────────────────────────────────
# The hero eats a row of dots. Behind it, a ghost with a sack quietly
# puts every dot back. The hero turns round, sees the dots, and the
# ghost drops the sack and runs. The hero eats the sack.


def _thief(frame: int, width: int) -> list[Sprite]:
    out: list[Sprite] = []
    left, right = 2, width - 3
    hero_x = _at(frame, 0, 40, left, right) if frame < 52 else _at(frame, 52, 80, right, left)
    ghost_x = _at(frame, 6, 46, left - 6, right - 6) if frame < 50 else _at(frame, 50, 64, right - 6, -3)
    # Each dot: eaten on the hero's first pass, put back by the ghost,
    # then eaten again as the hero walks back.
    first_pass_reach = hero_x if frame < 52 else right
    restore_reach = ghost_x if frame < 50 else right - 6
    for x in range(left, right + 1, 2):
        eaten_first = x <= first_pass_reach
        restored = x <= restore_reach
        eaten_again = frame >= 52 and x >= hero_x
        if not eaten_first or (restored and not eaten_again):
            out.append(Sprite(FLOOR, x, "·", DOT_COLOR))
    if frame < 50:
        out.append(Sprite(FLOOR, ghost_x, "Ω", GHOST_COLORS[1]))
        out.append(Sprite(FLOOR - 1, ghost_x + 1, "$", BAG))
    else:
        out.append(Sprite(FLOOR, ghost_x, "ω", SCARED))
        if hero_x > right - 6:
            out.append(Sprite(FLOOR, right - 5, "$", BAG))
    glyph = ">" if frame < 46 else "<"
    out.append(Sprite(FLOOR, hero_x, glyph, HERO_COLOR))
    if 46 <= frame < 52:
        out.append(_say(FLOOR - 2, hero_x, "?!"))
    if frame >= 84:
        out.append(_say(FLOOR - 2, hero_x, "Crunchy."))
    return out


SCENES = [
    Scene("BOO!", 100, _boo),
    Scene("CONGA", 104, _conga),
    Scene("DOT THIEF", 100, _thief),
]


def scene_for_level(level: int) -> Scene:
    """The scene after an intermission level (2, 5, 9, 13, ...), in turn."""
    shown_before = sum(1 for lvl in range(2, level) if lvl == 2 or (lvl >= 5 and (lvl - 1) % 4 == 0))
    return SCENES[shown_before % len(SCENES)]
