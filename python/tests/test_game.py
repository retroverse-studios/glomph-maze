"""Gameplay rules: pellets, scatter danger, extra lives, wrapping, levels."""

from pathlib import Path

from glomph.entities import Direction, GhostState
from glomph.game import GamePhase, create_game, next_level, tick
from glomph.maze import load_maze


def load(tmp_path: Path, text: str):
    path = tmp_path / "m.txt"
    path.write_text(text, encoding="utf-8")
    return load_maze(path)


OPEN = "1 7x5\n#######\n#.....#\n#.o...#\n#.....#\n#######\n"


def playing(tmp_path: Path, text: str = OPEN):
    state = create_game(load(tmp_path, text)[0])
    state.phase = GamePhase.PLAYING
    # Keep ghosts deterministic: one ghost, parked far from the hero.
    state.ghosts = state.ghosts[:1]
    state.ghosts[0].row, state.ghosts[0].col = 3, 5
    state.ghosts[0].move_counter = 0  # odd after increment -> stays put
    state.hero.row, state.hero.col = 1, 1
    state.hero.direction = Direction.NONE
    state.hero.next_direction = Direction.NONE
    return state


def test_scatter_ghost_is_still_deadly(tmp_path: Path) -> None:
    state = playing(tmp_path)
    ghost = state.ghosts[0]
    ghost.row, ghost.col = state.hero.row, state.hero.col
    ghost.state = GhostState.SCATTER
    ghost.move_counter = 0
    events = tick(state)
    assert "death" in events
    assert state.lives == 2


def test_hero_stepping_onto_ghost_dies_before_ghost_moves(tmp_path: Path) -> None:
    state = playing(tmp_path)
    ghost = state.ghosts[0]
    ghost.row, ghost.col = 1, 2
    ghost.state = GhostState.HUNTING
    ghost.move_counter = 1  # would move this tick if it got the chance
    state.hero.direction = Direction.RIGHT
    events = tick(state)
    assert "death" in events
    assert state.lives == 2


def test_extra_life_awarded_on_large_jump_and_only_once(tmp_path: Path) -> None:
    state = playing(tmp_path)
    state.score = 9890  # +10 dot under the hero, then +200 for the ghost
    ghost = state.ghosts[0]
    ghost.row, ghost.col = state.hero.row, state.hero.col
    ghost.state = GhostState.FRIGHTENED
    ghost.frightened_timer = 50
    ghost.move_counter = 0
    events = tick(state)  # +200 for the ghost -> 10100, crossing 10000
    assert state.score == 10100
    assert "extra_life" in events
    assert state.lives == 4
    events = tick(state)
    assert "extra_life" not in events
    assert state.lives == 4


def test_level_not_won_while_pellet_remains(tmp_path: Path) -> None:
    # Eat the only dot; the pellet remains, so the level is not complete.
    state2 = playing(tmp_path, "1 5x3\n#####\n#.o #\n#####\n")
    state2.ghosts = []
    state2.maze.remove_dot(1, 1)
    tick(state2)
    assert state2.phase != GamePhase.WON


def test_hero_does_not_wrap_vertically(tmp_path: Path) -> None:
    text = "1 5x4\n#...#\n#...#\n#...#\n#...#\n"
    state = playing(tmp_path, text)
    state.ghosts = []
    state.hero.row, state.hero.col = 0, 2
    state.hero.direction = Direction.UP
    tick(state)
    assert state.hero.row == 0


def test_hero_cannot_enter_ghost_house_door(tmp_path: Path) -> None:
    state = playing(tmp_path, "1 5x3\n#####\n#.= #\n#####\n")
    state.ghosts = []
    state.hero.row, state.hero.col = 1, 1
    assert not state.maze.is_passable(1, 2)
    assert state.maze.is_passable(1, 2, ghost=True)


def test_next_level_preserves_score_and_lives(tmp_path: Path) -> None:
    mazes = load(tmp_path, "2 5x3\n#####\n#.  #\n#####\n#####\n#   #\n#####\n")
    state = create_game(mazes[0])
    state.score = 1230
    state.lives = 2
    advanced = next_level(state, mazes)
    assert advanced.level == 2
    assert advanced.score == 1230
    assert advanced.lives == 2
    assert advanced.maze is mazes[1]
