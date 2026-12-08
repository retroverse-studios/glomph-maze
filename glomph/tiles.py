"""MyMan's tile and sprite files, for the large and huge cell sizes.

A file starts `WxH`, optionally `~FLAGS` and `KEY=VALUE` arguments, then
lists glyphs: a hex index (a CP437 code for tiles, a sprite number for
sprites), optionally `~C` for its colour, then H lines each starting
with `:` and holding up to W characters (short lines pad with spaces).
This follows readfont() in MyMan's src/sprite_io.c.

Each maze cell draws as the tile for its character's CP437 code. Sprites
are twice a tile in each direction and centred on their cell. In a
sprite, CP437 code 0 (written as U+2008 in the files) is transparent and
a space is opaque, which is how the eyes cut pupils out of a ghost.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .entities import Direction, GhostState

# Size name -> (tile file, sprite file), as MyMan's size variants used them:
# "large" is the 2:1 conversion of MyMan's default bitmap tiles,
# "huge" is its xlarge ASCII-art set.
TILESETS = {
    "large": ("chr4h.txt", "spr8h.txt"),
    "huge": ("chr5x3.txt", "spr10x6.txt"),
}

CLEAR = "\u2008"  # CP437 code 0: transparent in a sprite, blank in a tile

# Sprite numbers, from MyMan's include/utils.h.
SPRITE_FRUIT = 0x00
SPRITE_MEAN = 0x08  # two frames
SPRITE_EYES = 0x0A  # one per direction: up, left, down, right
SPRITE_BLUE = 0x0E  # two frames
SPRITE_HERO = 0x10  # four frames per direction
SPRITE_WHITE = 0x35  # two frames: a frightened ghost about to recover
SPRITE_LIFE = 0x37

# Offsets from SPRITE_HERO for each direction (MyMan's logic.c).
_HERO_DIR = {Direction.UP: 0, Direction.LEFT: 4, Direction.RIGHT: 12, Direction.DOWN: 16, Direction.NONE: 4}
_EYES_DIR = {Direction.UP: 0, Direction.LEFT: 1, Direction.DOWN: 2, Direction.RIGHT: 3, Direction.NONE: 1}


@dataclass
class Font:
    """A tile or sprite set: glyphs of `height` lines, `width` columns each."""

    width: int
    height: int
    glyphs: dict[int, list[str]] = field(default_factory=dict)
    colors: dict[int, int] = field(default_factory=dict)

    def glyph(self, index: int) -> list[str]:
        return self.glyphs.get(index) or [" " * self.width] * self.height


_HEADER = re.compile(r"\s*(\d+)\s*[xX]\s*(\d+)")
_INDEX = re.compile(r"([0-9A-Fa-f]+)(?:~([0-9A-Fa-f]+))?")


def parse_font(text: str) -> Font:
    lines = text.lstrip("﻿").splitlines()
    match = _HEADER.match(lines[0]) if lines else None
    if not match:
        raise ValueError("tile file has no WxH dimension line")
    font = Font(int(match.group(1)), int(match.group(2)))
    if not (1 <= font.width <= 64 and 1 <= font.height <= 64):
        raise ValueError(f"glyph size {font.width}x{font.height} out of range")
    i = 1
    while i < len(lines):
        found = _INDEX.fullmatch(lines[i].strip())
        i += 1
        if not found:
            continue
        index = int(found.group(1), 16)
        rows: list[str] = []
        while len(rows) < font.height and i < len(lines):
            line = lines[i]
            i += 1
            if line.startswith(":"):
                rows.append(line[1 : 1 + font.width].ljust(font.width))
        if 0 <= index <= 255 and len(rows) == font.height:
            font.glyphs[index] = rows
            if found.group(2):
                font.colors[index] = int(found.group(2), 16) & 0x0F
    return font


def load_font(path: Path) -> Font:
    return parse_font(path.read_text(encoding="utf-8"))


@dataclass
class Tileset:
    tiles: Font
    sprites: Font


def load_tilesets(assets_dir: Path) -> dict[str, Tileset]:
    """Every size whose tile and sprite files are present."""
    found: dict[str, Tileset] = {}
    for size, (tile_file, sprite_file) in TILESETS.items():
        tiles, sprites = assets_dir / "tiles" / tile_file, assets_dir / "sprites" / sprite_file
        if tiles.is_file() and sprites.is_file():
            try:
                found[size] = Tileset(load_font(tiles), load_font(sprites))
            except (ValueError, OSError):
                continue
    return found


# ── Which sprite to show ────────────────────────────────────────────────


def hero_sprite(direction: Direction, frame: int) -> int:
    return SPRITE_HERO + _HERO_DIR[direction] + frame % 4


def ghost_sprite(state: GhostState, direction: Direction, frame: int, flashing: bool) -> int:
    if state == GhostState.EYES:
        return SPRITE_EYES + _EYES_DIR[direction]
    if state == GhostState.FRIGHTENED:
        return (SPRITE_WHITE if flashing else SPRITE_BLUE) + frame % 2
    return SPRITE_MEAN + frame % 2


def fruit_sprite(fruit: int) -> int:
    return SPRITE_FRUIT + fruit % 8
