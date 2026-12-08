"""MyMan tile and sprite files for the large and huge sizes."""

from pathlib import Path

import pytest

from glomph.entities import Direction, GhostState
from glomph.renderer import View, pick_size
from glomph.tiles import (
    SPRITE_BLUE,
    SPRITE_EYES,
    SPRITE_HERO,
    SPRITE_MEAN,
    TILESETS,
    ghost_sprite,
    hero_sprite,
    load_tilesets,
    parse_font,
)

ASSETS = Path(__file__).parent.parent / "assets"


def test_parse_font_reads_glyphs_colours_and_pads_short_lines() -> None:
    font = parse_font('﻿3x2 ABOUT="test"\n\n41~C\n:abc\n:d\n20\n:   \n:   \n')
    assert (font.width, font.height) == (3, 2)
    assert font.glyph(0x41) == ["abc", "d  "]
    assert font.colors[0x41] == 12
    assert font.glyph(0x99) == ["   ", "   "]  # missing glyphs are blank


def test_parse_font_rejects_a_file_without_dimensions() -> None:
    with pytest.raises(ValueError):
        parse_font("hello\n")


def test_shipped_tilesets_load_with_sprites_twice_the_tile_size() -> None:
    if not (ASSETS / "tiles").is_dir():
        pytest.skip("repository assets not present")
    sets = load_tilesets(ASSETS)
    assert set(sets) == set(TILESETS)
    for tileset in sets.values():
        assert tileset.sprites.width == 2 * tileset.tiles.width
        assert tileset.sprites.height == 2 * tileset.tiles.height
        for index in (SPRITE_MEAN, SPRITE_EYES, SPRITE_BLUE, SPRITE_HERO):
            assert index in tileset.sprites.glyphs


def test_sprite_numbers_follow_myman() -> None:
    assert hero_sprite(Direction.UP, 0) == 0x10
    assert hero_sprite(Direction.LEFT, 1) == 0x15
    assert hero_sprite(Direction.RIGHT, 0) == 0x1C
    assert hero_sprite(Direction.DOWN, 3) == 0x23
    assert ghost_sprite(GhostState.EYES, Direction.RIGHT, 0, False) == 0x0D
    assert ghost_sprite(GhostState.FRIGHTENED, Direction.UP, 1, False) == 0x0F
    assert ghost_sprite(GhostState.HUNTING, Direction.UP, 3, False) == 0x09


def test_auto_picks_large_only_when_the_whole_maze_fits() -> None:
    if not (ASSETS / "tiles").is_dir():
        pytest.skip("repository assets not present")
    view = View(tilesets=load_tilesets(ASSETS))
    assert pick_size(view, 28, 31, 120, 70) == "large"
    assert pick_size(view, 28, 31, 80, 40) == "small"
    assert pick_size(View(size="huge", tilesets=view.tilesets), 28, 31, 80, 40) == "huge"
    assert pick_size(View(size="large"), 28, 31, 200, 80) == "small"  # files missing: fall back


class _Screen:
    """Just enough of a curses window to render into."""

    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        self.rows = [[" "] * width for _ in range(height)]

    def getmaxyx(self) -> tuple[int, int]:
        return self.height, self.width

    def erase(self) -> None:
        self.rows = [[" "] * self.width for _ in range(self.height)]

    def refresh(self) -> None:
        pass

    def addstr(self, y: int, x: int, text: str, attr: int = 0) -> None:
        for i, ch in enumerate(text):
            if 0 <= y < self.height and 0 <= x + i < self.width:
                self.rows[y][x + i] = ch

    def text(self) -> str:
        return "\n".join("".join(row) for row in self.rows)


@pytest.mark.parametrize("size", ["large", "huge"])
def test_tiled_sizes_draw_and_scroll_in_a_small_screen(size: str) -> None:
    if not (ASSETS / "tiles").is_dir():
        pytest.skip("repository assets not present")
    from glomph.game import create_game, tick
    from glomph.maze import load_maze
    from glomph.renderer import render

    state = create_game(load_maze(ASSETS / "mazes" / "maze.txt")[0])
    for _ in range(20):
        tick(state)
    screen = _Screen(80, 30)
    render(screen, state, View(size=size, tilesets=load_tilesets(ASSETS)))  # type: ignore[arg-type]
    text = screen.text()
    assert "SCORE" in text and "DOTS" in text
    assert "Terminal too small" not in text
