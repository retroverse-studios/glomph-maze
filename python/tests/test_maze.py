"""Maze loading and dot/pellet bookkeeping."""

from pathlib import Path

import pytest

from glomph.maze import load_maze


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


def test_all_shipped_mazes_load() -> None:
    assets = Path(__file__).parent.parent.parent / "assets"
    if not (assets / "mazes").is_dir():
        pytest.skip("repository assets not present")
    from glomph.maze import find_mazes

    paths = find_mazes(assets)
    assert paths
    for path in paths:
        load_maze(path)  # must not raise


def test_decimal_metadata_does_not_crash(tmp_path: Path) -> None:
    text = "1 5x3 RHERO=1.5 CHERO=2\n#####\n#...#\n#####\n"
    maze = load_maze(write_maze(tmp_path, text))[0]
    assert maze.metadata.hero_row == 1.5
    assert maze.metadata.hero_col == 2
