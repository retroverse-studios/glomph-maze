"""Renderer helpers that do not need a terminal."""

from glomph import CREDITS
from glomph.renderer import PALETTE, View, _nearest_xterm, _second_column, cell_width


def test_two_column_walls_continue_their_lines() -> None:
    assert _second_column("═") == "═"
    assert _second_column("╔") == "═"
    assert _second_column("╗") == " "
    assert _second_column("─") == "─"
    assert _second_column("│") == " "
    assert _second_column("█") == "█"


def test_auto_size_falls_back_to_one_column() -> None:
    view = View(size="auto")
    assert cell_width(view, 28, 31, 80, 40) == 2
    assert cell_width(view, 28, 31, 50, 40) == 1
    assert cell_width(View(size="tiny"), 28, 31, 200, 80) == 1


def test_palette_maps_to_matching_xterm_colours() -> None:
    assert _nearest_xterm(PALETTE[12]) == 196  # light red
    assert _nearest_xterm(PALETTE[14]) == 226  # yellow


def test_credits_name_myman_and_its_author() -> None:
    assert "MyMan" in CREDITS
    assert "Benjamin C. Wiley Sittler" in CREDITS
    assert "MIT" in CREDITS
