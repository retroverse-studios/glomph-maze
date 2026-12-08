"""Gameplay rules: pellets, scatter danger, extra lives, wrapping, levels."""

from pathlib import Path

import pytest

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
    state.speed.ghost_base = 1000.0  # ghosts effectively parked unless a test says otherwise
    state.hero.row, state.hero.col = 1, 1
    state.hero.direction = Direction.NONE
    state.hero.next_direction = Direction.NONE
    return state


def test_scatter_ghost_is_still_deadly(tmp_path: Path) -> None:
    state = playing(tmp_path)
    ghost = state.ghosts[0]
    ghost.row, ghost.col = state.hero.row, state.hero.col
    ghost.state = GhostState.SCATTER
    events = tick(state)
    assert "death" in events
    assert state.lives == 2


def test_hero_stepping_onto_ghost_dies_before_ghost_moves(tmp_path: Path) -> None:
    state = playing(tmp_path)
    ghost = state.ghosts[0]
    ghost.row, ghost.col = 1, 2
    ghost.state = GhostState.HUNTING
    ghost.move_budget = 1.0  # would move this tick if it got the chance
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


def test_hero_wraps_vertically_through_open_edges(tmp_path: Path) -> None:
    # Same rule as the C engine: leaving the top edge enters the bottom
    # edge when the cell there is open (vertical tunnels rely on it).
    text = "1 5x4\n#...#\n#...#\n#...#\n#...#\n"
    state = playing(tmp_path, text)
    state.ghosts = []
    state.hero.row, state.hero.col = 0, 2
    state.hero.direction = Direction.UP
    tick(state)
    assert state.hero.row == 3


def test_hero_does_not_wrap_into_a_wall(tmp_path: Path) -> None:
    text = "1 5x4\n#...#\n#...#\n#...#\n#####\n"
    state = playing(tmp_path, text)
    state.ghosts = []
    state.hero.row, state.hero.col = 0, 2
    state.hero.direction = Direction.UP
    tick(state)
    assert state.hero.row == 0


def test_zap_cells_teleport_the_hero(tmp_path: Path) -> None:
    # Leaving '<' leftward lands on the matching '>' further left
    # (wrapping round the edge), even though a wall is in the way.
    text = "1 7x3\n#######\n#<.#.>#\n#######\n"
    state = playing(tmp_path, text)
    state.ghosts = []
    state.hero.row, state.hero.col = 1, 1
    state.hero.next_direction = Direction.LEFT
    tick(state)
    assert (state.hero.row, state.hero.col) == (1, 5)
    # Carrying on leftward from the '>' is an ordinary step.
    tick(state)
    assert (state.hero.row, state.hero.col) == (1, 4)


def test_ghosts_start_in_c_engine_layout(tmp_path: Path) -> None:
    text = (
        "1 7x5 RGHOST=3.5 CGHOST=3.5 ROGHOST=2 COGHOST=1 RHERO=1.5 CHERO=1.5\n"
        "#######\n#.....#\n###=###\n#     #\n#######\n"
    )
    state = create_game(load(tmp_path, text)[0])
    cells = [(g.row, g.col) for g in state.ghosts]
    # Blinky above the house, then centre, left and right inside it.
    assert cells == [(1, 3), (3, 3), (3, 2), (3, 4)]


def test_ghost_count_comes_from_the_header(tmp_path: Path) -> None:
    text = "2 5x3 GHOSTS=2,6 RHERO=1.5 CHERO=1.5\n#####\n#.  #\n#####\n#####\n#.  #\n#####\n"
    mazes = load(tmp_path, text)
    assert len(create_game(mazes[0]).ghosts) == 2
    assert len(create_game(mazes[1]).ghosts) == 6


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
    assert advanced.maze_index == 1
    assert advanced.maze.grid == mazes[1].grid


def ghost_cells_moved(tmp_path: Path, ticks: int, **speed: float) -> int:
    """Cells one hunting ghost covers in `ticks` ticks on a long loop."""
    ring = "1 12x3\n############\n            \n############\n"
    state = create_game(load(tmp_path, ring)[0])
    state.phase = GamePhase.PLAYING
    state.maze.dot_count = 1  # keep the level from being "won"
    state.ghosts = state.ghosts[:1]
    for name, value in speed.items():
        setattr(state.speed, name, value)
    ghost = state.ghosts[0]
    ghost.state = GhostState.HUNTING
    ghost.scatter_timer = 0
    state.wave_index = 99  # no scatter/chase changes during the test
    ghost.row, ghost.col = 1, 6
    state.hero.row, state.hero.col = 1, 0
    moved = 0
    for _ in range(ticks):
        # Keep the hero directly behind the ghost so it never gets caught
        # and the ghost, which cannot reverse, keeps running the loop.
        state.hero.col = (ghost.col + 6) % 12
        state.hero.direction = Direction.NONE
        before = ghost.col
        tick(state)
        moved += (before - ghost.col) % 12 if ghost.direction == Direction.LEFT else (ghost.col - before) % 12
    return moved


def test_ghosts_are_slightly_slower_than_the_hero_at_normal_speed(tmp_path: Path) -> None:
    # 0.12s per hero move against 0.14s per ghost move: six cells in seven ticks.
    moved = ghost_cells_moved(tmp_path, 700)
    assert 595 <= moved <= 605


def test_speed_presets_all_keep_ghosts_slower_but_moving(tmp_path: Path) -> None:
    from glomph.game import SpeedConfig

    for preset in (SpeedConfig.slow(), SpeedConfig.normal(), SpeedConfig.fast()):
        chase = preset.ghost_speed(GhostState.HUNTING)
        fright = preset.ghost_speed(GhostState.FRIGHTENED)
        assert 0.75 < chase < 1.0
        assert 0.5 < fright < chase
        assert preset.ghost_speed(GhostState.EYES) >= 2.0


def test_in_game_speed_change_keeps_ghost_ratio(tmp_path: Path) -> None:
    from glomph.game import SpeedConfig

    speed = SpeedConfig.normal()
    before = speed.ghost_speed(GhostState.HUNTING)
    for _ in range(3):
        speed.set_hero_tick(speed.hero_tick - 0.02)
    assert speed.hero_tick < 0.07
    assert abs(speed.ghost_speed(GhostState.HUNTING) - before) < 1e-9


def test_fast_ghost_cannot_jump_over_the_hero(tmp_path: Path) -> None:
    state = playing(tmp_path)
    state.speed.ghost_base = state.speed.hero_tick / 3  # three cells per tick
    ghost = state.ghosts[0]
    ghost.state = GhostState.HUNTING
    ghost.direction = Direction.LEFT
    ghost.row, ghost.col = 1, 5
    state.hero.row, state.hero.col = 1, 3  # two cells away, standing still
    events = tick(state)
    assert "death" in events


# ── Level progression, difficulty and fruit (MyMan rules) ──


def test_game_never_runs_out_of_mazes(tmp_path: Path) -> None:
    from glomph.game import next_maze_index

    mazes = load(tmp_path, "3 5x3 FLIP_TO=1\n" + "#####\n#.  #\n#####\n" * 3)
    # Every level changes maze; after the last, back to FLIP_TO.
    assert [next_maze_index(i, 1, mazes) for i in range(3)] == [1, 2, 1]


def test_flag_bit0_changes_maze_only_after_intermission_levels(tmp_path: Path) -> None:
    from glomph.game import is_intermission_level, next_maze_index

    mazes = load(tmp_path, "2 5x3~1\n" + "#####\n#.  #\n#####\n" * 2)
    assert [lvl for lvl in range(1, 15) if is_intermission_level(lvl)] == [2, 5, 9, 13]
    assert next_maze_index(0, 1, mazes) == 0
    assert next_maze_index(0, 2, mazes) == 1


def test_flag_bit1_stays_on_the_last_maze(tmp_path: Path) -> None:
    from glomph.game import next_maze_index

    mazes = load(tmp_path, "2 5x3~2\n" + "#####\n#.  #\n#####\n" * 2)
    assert next_maze_index(1, 1, mazes) == 1


def test_replayed_maze_has_its_dots_back(tmp_path: Path) -> None:
    mazes = load(tmp_path, "1 5x3\n#####\n#.. #\n#####\n")
    state = create_game(mazes[0])
    state.maze.remove_dot(1, 1)
    again = next_level(state, mazes)
    assert again.maze.dot_count == 2
    assert again.level == 2


def test_each_level_is_faster_and_frightens_for_less(tmp_path: Path) -> None:
    from glomph.game import fright_seconds

    rows = ("o" + "." * 27 + "\n") * 4 + ("#" * 28 + "\n") * 27
    maze = load(tmp_path, "1 28x31\n" + rows)[0]
    assert maze.metadata.pellets == 4
    assert fright_seconds(maze, 1) == 7.0
    assert fright_seconds(maze, 3) == 5.0
    assert fright_seconds(maze, 6) == 2.0
    assert fright_seconds(maze, 8) == 2.0  # our floor; MyMan reaches zero here
    state = create_game(maze)
    later = next_level(state, [maze])
    assert later.speed.hero_tick < state.speed.hero_tick
    ratio = later.speed.ghost_speed(GhostState.HUNTING) / state.speed.ghost_speed(GhostState.HUNTING)
    assert abs(ratio - 1) < 1e-9  # everything speeds up together


def test_game_speed_tops_out_at_double() -> None:
    from glomph.game import level_speed_factor

    assert level_speed_factor(1) == 1.0
    assert 1.005 < level_speed_factor(2) < 1.007
    assert level_speed_factor(500) == 2.0


def test_fruit_appears_after_its_share_of_dots_and_scores(tmp_path: Path) -> None:
    from glomph.game import FRUIT_SCORES

    wall = "#" * 32
    row = "#" + "." * 30 + "#"
    text = f"1 32x3 RFRUIT=1.5 CFRUIT=20.5 RHERO=1.5 CHERO=1.5\n{wall}\n{row}\n{wall}\n"
    state = playing(tmp_path, text)
    state.ghosts = []
    state.hero.row, state.hero.col = 1, 1
    state.maze.remove_dot(1, 1)
    state.dots_eaten = 1
    state.hero.direction = Direction.RIGHT
    events: list[str] = []
    for _ in range(19):
        events += tick(state)
    # 70/244 of 30 dots is 8: the fruit came out on the 8th dot, and the
    # hero walked over it at column 20.
    assert "fruit_appears" in events
    assert f"fruit:{FRUIT_SCORES[0]}" in events
    assert state.fruit_timer == 0
    assert state.fruit_score_timer > 0


def test_fruit_value_rises_with_level() -> None:
    from glomph.game import FRUIT_SCORES, fruit_index

    values = [FRUIT_SCORES[fruit_index(lvl)] for lvl in (1, 2, 3, 4, 5, 13, 20)]
    assert values == [100, 300, 500, 500, 700, 5000, 5000]


def test_lives_and_ghost_count_options_carry_across_levels(tmp_path: Path) -> None:
    mazes = load(tmp_path, "1 5x3\n#####\n#.  #\n#####\n")
    state = create_game(mazes[0], lives=5, ghost_count=2)
    assert state.lives == 5
    assert len(state.ghosts) == 2
    assert len(next_level(state, mazes).ghosts) == 2


# ── Ghost house ──

HOUSE = (
    "1 9x7 RGHOST=3.5 CGHOST=4.5 ROGHOST=2 COGHOST=1 RHERO=5.5 CHERO=1.5\n"
    "#########\n"
    "#.......#\n"
    "#.##=##.#\n"
    "#.#   #.#\n"
    "#.#####.#\n"
    "#.......#\n"
    "#########\n"
)


def test_ghosts_leave_the_house_one_at_a_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import glomph.game as game

    monkeypatch.setattr(game, "_check_collisions", lambda state, events: False)  # hero can't be caught
    state = create_game(load(tmp_path, HOUSE)[0])
    state.phase = GamePhase.PLAYING
    assert [g.house_timer > 0 for g in state.ghosts] == [False, True, True, True]
    timers = [g.house_timer for g in state.ghosts[1:]]
    assert timers == sorted(timers) and len(set(timers)) == 3  # staggered
    step = state.seconds_to_ticks(game.RELEASE_SECONDS)
    left_at = {}
    for t in range(1, 6 * step):
        tick(state)
        for i, g in enumerate(state.ghosts):
            if i and i not in left_at and g.row < 2:
                left_at[i] = t
    # Each ghost gets out, in order, about RELEASE_SECONDS apart.
    assert sorted(left_at) == [1, 2, 3]
    assert left_at[1] < left_at[2] < left_at[3]
    assert left_at[2] - left_at[1] >= step - 2


def test_death_puts_ghosts_back_in_the_house(tmp_path: Path) -> None:
    state = create_game(load(tmp_path, HOUSE)[0])
    for g in state.ghosts:
        g.house_timer = 0
    state.lives = 2
    state.phase = GamePhase.DYING
    state.phase_timer = 1
    tick(state)
    assert all(g.house_timer > 0 for g in state.ghosts[1:])


# ── Demo autopilot ──


def test_autopilot_clears_a_small_level(tmp_path: Path) -> None:
    from glomph.autopilot import choose_direction

    state = create_game(load(tmp_path, HOUSE)[0])
    for _ in range(2000):
        if state.phase == GamePhase.PLAYING:
            state.hero.next_direction = choose_direction(state)
        tick(state)
        if state.phase in (GamePhase.WON, GamePhase.GAME_OVER):
            break
    assert state.phase == GamePhase.WON
