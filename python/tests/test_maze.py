"""Maze loading and dot/pellet bookkeeping."""

from functools import lru_cache
from pathlib import Path

import pytest

from glomph.game import create_game
from glomph.maze import DOT, PELLET, Maze, find_mazes, load_maze


def write_maze(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "testmaze.txt"
    path.write_text(text, encoding="utf-8")
    return path


TINY = "1 5x3\n#####\n#.o #\n#####\n"


def test_pellets_count_toward_completion(tmp_path: Path) -> None:
    maze = load_maze(write_maze(tmp_path, TINY))[0]
    # 1 dot + 1 power pellet — both must be eaten to finish the level.
    assert maze.dot_count == 2
    assert maze.remove_dot(1, 2) == "pellet"
    assert maze.dot_count == 1
    assert maze.remove_dot(1, 1) == "dot"
    assert maze.dot_count == 0


def test_truncated_grid_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="truncated|expected"):
        load_maze(write_maze(tmp_path, "1 5x3\n#####\n"))


def test_absurd_dimensions_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="dimension|too large"):
        load_maze(write_maze(tmp_path, "1 99999x99999\n#####\n"))


def test_negative_metadata_offsets_parse(tmp_path: Path) -> None:
    text = "1 5x3 CGHOST=-1 RGHOST=1\n#####\n#...#\n#####\n"
    maze = load_maze(write_maze(tmp_path, text))[0]
    assert maze.metadata.ghost_col == -1


@lru_cache(maxsize=1)
def shipped_levels() -> list[tuple[str, int, Maze]]:
    """Every level of every shipped maze file as (file, level number, maze)."""
    assets = Path(__file__).parent.parent.parent / "assets"
    if not (assets / "mazes").is_dir():
        pytest.skip("repository assets not present")
    paths = find_mazes(assets)
    assert paths
    return [(p.stem, n, maze) for p in paths for n, maze in enumerate(load_maze(p), start=1)]


def unreachable_dots(maze: Maze) -> int:
    """Dots and pellets the hero cannot get to from its start cell."""
    start = (int(maze.metadata.hero_row), int(maze.metadata.hero_col))
    seen = {start}
    todo = [start]
    while todo:
        row, col = todo.pop()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = maze.zap_exit(row, col, dr, dc)
            if nxt is None:
                nxt = ((row + dr) % maze.height, (col + dc) % maze.width)
                if not maze.is_passable(*nxt):
                    continue
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return sum(
        1
        for r in range(maze.height)
        for c in range(maze.width)
        if maze.cell_types[r][c] in (DOT, PELLET) and (r, c) not in seen
    )


# Levels whose maze text walls some dots off from the hero (checked by
# eye: the dots sit in sealed corridors or boxed-in cells). These are
# problems in the maze files, not in the loader. Listed so that any new
# unwinnable level fails the test.
KNOWN_UNWINNABLE = {
    ("kcm", 3),
    ("salomon", 11),
    ("salomon", 23),
    ("salomon", 38),
    ("salomon", 39),
    ("scheme", 2),
}


def test_all_shipped_mazes_load() -> None:
    assert len(shipped_levels()) > 1000  # loading must not raise


def test_every_shipped_level_is_winnable() -> None:
    bad = set()
    for name, number, maze in shipped_levels():
        assert maze.dot_count > 0, f"{name} level {number} has nothing to eat"
        hero = (int(maze.metadata.hero_row), int(maze.metadata.hero_col))
        assert maze.is_passable(*hero), f"{name} level {number}: hero starts in a wall"
        if unreachable_dots(maze):
            bad.add((name, number))
    assert bad == KNOWN_UNWINNABLE


def test_every_shipped_level_starts_ghosts_on_open_cells() -> None:
    for name, number, maze in shipped_levels():
        for ghost in create_game(maze).ghosts:
            assert maze.is_passable(ghost.row, ghost.col, ghost=True), f"{name} level {number}"


def test_positions_are_read_per_level(tmp_path: Path) -> None:
    level = "#####\n#. .#\n#####\n"
    text = "3 5x3 RHERO=1.5 CHERO=1.5,3.5\n" + level * 3
    mazes = load_maze(write_maze(tmp_path, text))
    # A list holds one value per level and repeats when it runs out.
    assert [m.metadata.hero_col for m in mazes] == [1.5, 3.5, 1.5]
    assert [m.metadata.hero_row for m in mazes] == [1.5, 1.5, 1.5]


def test_header_can_continue_over_several_lines(tmp_path: Path) -> None:
    text = '1 5x3 \\\r\n  RHERO=1.5 \\\r\n  ABOUT="two words"\r\n#####\r\n#. o#\r\n#####\r\n'
    maze = load_maze(write_maze(tmp_path, text))[0]
    assert maze.metadata.hero_row == 1.5
    assert maze.metadata.about == "two words"
    assert maze.cell_types[1] == ["wall", "dot", "empty", "pellet", "wall"]


def test_cells_are_classified_like_the_c_engine(tmp_path: Path) -> None:
    #        wall dot pellet(■) wall-centre(•) door zap text digit filler(U+2008)
    row = "║·■•=<A1\u2008"
    maze = load_maze(write_maze(tmp_path, f"1 9x1\n{row}\n"))[0]
    assert maze.cell_types[0] == [
        "wall",
        "dot",
        "pellet",
        "wall",
        "door",
        "zap_left",
        "empty",
        "wall",
        "wall",
    ]


def test_decimal_metadata_does_not_crash(tmp_path: Path) -> None:
    text = "1 5x3 RHERO=1.5 CHERO=2\n#####\n#...#\n#####\n"
    maze = load_maze(write_maze(tmp_path, text))[0]
    assert maze.metadata.hero_row == 1.5
    assert maze.metadata.hero_col == 2


def test_header_flags_flip_to_and_colours(tmp_path: Path) -> None:
    header = '2 5x3~3 FLIP_TO=1 MORTAR_COLORS="\\x02\\x0c" DOT_COLORS="\\x0e"\n'
    a, b = load_maze(write_maze(tmp_path, header + "#####\n#.o.#\n#####\n" * 2))
    assert (a.metadata.flags, a.metadata.flip_to) == (3, 1)
    assert (a.metadata.mortar_color, b.metadata.mortar_color) == (2, 12)
    assert a.metadata.dot_color == b.metadata.dot_color == 14
    assert a.metadata.pellets == 1


def test_default_maze_is_myman_layout() -> None:
    from glomph.__main__ import DEFAULT_MAZE, resolve_maze

    assets = Path(__file__).parent.parent.parent / "assets"
    if not (assets / "mazes").is_dir():
        pytest.skip("repository assets not present")
    assert DEFAULT_MAZE == "maze"
    assert resolve_maze(None, assets).stem == "maze"
