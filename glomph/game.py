"""Game engine: state management, scoring, scatter/chase waves, and speed control."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from enum import Enum

from .entities import Direction, Ghost, GhostState, Hero
from .maze import DOT, PELLET, Maze

# Ghosts leave the house one at a time: the Nth ghost inside waits
# N x this long at the start of each level and after each death. (Our
# own rule: MyMan releases them together.)
RELEASE_SECONDS = 2.0
GHOST_SCORE_SEQUENCE = [200, 400, 800, 1600]
EXTRA_LIFE_SCORES = [10000, 50000]

# Scatter/chase wave timing (in ticks): scatter, chase, scatter, chase, ...
# Classic Pac-Man: 7s scatter, 20s chase, 7s, 20s, 5s, 20s, 5s, then chase forever
SCATTER_CHASE_WAVES = [
    (70, 200),  # 7s scatter, 20s chase
    (70, 200),
    (50, 200),
    (50, 0),  # Final: 5s scatter then permanent chase
]


# ── Level progression, after MyMan's include/utils.h and src/logic.c ──

# Fright time starts at 7 seconds and drops by 1 second a level, scaled
# for maze size and pellet count. From level 8 a pellet only turns the
# ghosts round.
FRIGHT_SECONDS_START = 7.0
FRIGHT_SECONDS_STEP = 1.0
# Our own floor: MyMan's fright time reaches zero at level 8, after which a
# pellet only turns the ghosts round. We keep two seconds so pellets still
# matter late in a game.
FRIGHT_SECONDS_MIN = 2.0
# The game gets 0.6% faster every level, until it is twice as fast.
SPEEDUP_PER_LEVEL = 1000 / 166667
MAX_SPEEDUP = 2.0
# Bonus fruit appears after 70 and 170 of every 244 dots, stays for
# 7.5 seconds (scaled for maze size), and is worth more on later levels.
FRUIT_DOTS = (70 / 244, 170 / 244)
FRUIT_SECONDS = 7.5
FRUIT_SCORES = [100, 300, 500, 700, 1000, 2000, 3000, 5000]
FRUIT_SCORE_SHOW_SECONDS = 2.0


def fruit_index(level: int) -> int:
    """Which bonus fruit a level gets (MyMan's BONUS macro)."""
    if level < 4:
        return level - 1
    if level < 15:
        return (level + 1) // 2
    return len(FRUIT_SCORES) - 1


def is_intermission_level(level: int) -> bool:
    """Levels after which MyMan shows an intermission: 2, 5, 9, 13, ..."""
    return level == 2 or (level >= 5 and (level - 1) % 4 == 0)


def next_maze_index(index: int, finished_level: int, mazes: list[Maze]) -> int:
    """Which maze in the file follows, after finishing `finished_level`.

    MyMan rules: change maze every level, or only after intermission
    levels if bit 0 of the header flags is set. Past the last maze, go
    back to FLIP_TO, or stay on the last maze if bit 1 is set.
    """
    meta = mazes[index].metadata
    if meta.flags & 1 and not is_intermission_level(finished_level):
        return index
    nxt = (index + 1) % len(mazes)
    if nxt == 0:
        nxt = meta.flip_to % len(mazes)
        if meta.flags & 2:
            nxt = len(mazes) - 1
    return nxt


def _complexity(maze: Maze) -> float:
    """MyMan's COMPLEXITY_ADJUST: timers scale with maze size (28x31 = 1)."""
    return (maze.width + maze.height) / (28 + 31)


def fright_seconds(maze: Maze, level: int) -> float:
    """How long ghosts stay frightened after a pellet on this level."""
    base = max(FRIGHT_SECONDS_MIN, FRIGHT_SECONDS_START - FRIGHT_SECONDS_STEP * (level - 1))
    pellets = maze.metadata.pellets or 4
    return base * _complexity(maze) * 4 / pellets


def level_speed_factor(level: int) -> float:
    """How much faster than level 1 the game runs on this level."""
    return min(MAX_SPEEDUP, 1 / max(1 / MAX_SPEEDUP, 1 - SPEEDUP_PER_LEVEL * (level - 1)))


# Limits for the in-game +/- speed control (seconds per hero move).
MIN_HERO_TICK = 0.04
MAX_HERO_TICK = 0.30


class GamePhase(Enum):
    READY = "ready"
    PLAYING = "playing"
    DYING = "dying"
    WON = "won"
    GAME_OVER = "game_over"


@dataclass
class SpeedConfig:
    """Game speed settings. All values in seconds per tick."""

    hero_tick: float = 0.12  # How often hero moves (higher = slower)
    ghost_base: float = 0.14  # Ghost base tick rate
    fright_tick: float = 0.18  # Ghost speed when frightened
    eyes_tick: float = 0.06  # Ghost eyes speed (fast return)

    def cells_per_tick(self, seconds_per_move: float) -> float:
        """Cells a ghost covers per game tick, given its seconds per move.

        The game ticks once per hero move, so this is the ghost's speed
        relative to the hero: below 1 is slower, above 1 is faster.
        """
        return self.hero_tick / max(seconds_per_move, 0.001)

    def ghost_speed(self, state: GhostState) -> float:
        """Cells per tick for a ghost in the given state."""
        if state == GhostState.FRIGHTENED:
            return self.cells_per_tick(self.fright_tick)
        if state == GhostState.EYES:
            return self.cells_per_tick(self.eyes_tick)
        return self.cells_per_tick(self.ghost_base)

    def set_hero_tick(self, hero_tick: float) -> None:
        """Change the overall game speed, keeping ghosts in proportion."""
        hero_tick = max(MIN_HERO_TICK, min(MAX_HERO_TICK, hero_tick))
        factor = hero_tick / self.hero_tick
        self.hero_tick = hero_tick
        self.ghost_base *= factor
        self.fright_tick *= factor
        self.eyes_tick *= factor

    @classmethod
    def slow(cls) -> SpeedConfig:
        return cls(hero_tick=0.16, ghost_base=0.18, fright_tick=0.22, eyes_tick=0.08)

    @classmethod
    def normal(cls) -> SpeedConfig:
        return cls()

    @classmethod
    def fast(cls) -> SpeedConfig:
        return cls(hero_tick=0.09, ghost_base=0.11, fright_tick=0.14, eyes_tick=0.04)


@dataclass
class GameState:
    """Complete game state."""

    maze: Maze
    hero: Hero
    ghosts: list[Ghost]
    score: int = 0
    lives: int = 3
    level: int = 1
    phase: GamePhase = GamePhase.READY
    phase_timer: int = 0
    ghosts_eaten_combo: int = 0
    dots_eaten: int = 0
    total_dots: int = 0
    ready_timer: int = 30
    tick_number: int = 0
    extra_lives_awarded: set[int] = field(default_factory=set)
    speed: SpeedConfig = field(default_factory=SpeedConfig)
    maze_index: int = 0  # which maze of the file is in play
    ghost_override: int | None = None  # --ghosts, kept across levels

    # Bonus fruit: on screen while fruit_timer > 0; its points are shown
    # where it was eaten while fruit_score_timer > 0.
    fruit_timer: int = 0
    fruit_score_timer: int = 0
    fruit_points: int = 0

    # Scatter/chase wave tracking
    wave_index: int = 0
    wave_timer: int = 0
    in_scatter: bool = True  # Start in scatter mode

    @property
    def dots_remaining(self) -> int:
        return self.maze.dot_count

    @property
    def tick_rate(self) -> float:
        """Current tick rate in seconds (for the main loop)."""
        return self.speed.hero_tick

    def seconds_to_ticks(self, seconds: float) -> int:
        return max(0, round(seconds / self.speed.hero_tick))

    @property
    def fruit_cell(self) -> tuple[int, int]:
        meta = self.maze.metadata
        return self.maze.nearest_passable(int(meta.fruit_row), int(meta.fruit_col))


def ghost_start(maze: Maze, index: int) -> tuple[int, int]:
    """Starting cell for ghost `index`, laid out as the C engine does.

    The header gives the ghost-house centre (RGHOST, CGHOST) and two
    offsets. The first ghost (Blinky) starts ROGHOST rows above the
    centre, outside the house. The second starts on the centre, the
    third and fourth COGHOST columns to its left and right. Any further
    ghosts start on the centre.
    """
    meta = maze.metadata
    row, col = meta.ghost_row, meta.ghost_col
    if index == 0 and meta.ghosts > 1:
        row -= meta.ghost_row_offset
    elif index == 2:
        col -= meta.ghost_col_offset
    elif index == 3:
        col += meta.ghost_col_offset
    return maze.nearest_passable(int(row), int(col), ghost=True)


def create_game(
    maze: Maze,
    speed: SpeedConfig | None = None,
    *,
    lives: int = 3,
    ghost_count: int | None = None,
    level: int = 1,
    maze_index: int = 0,
) -> GameState:
    """Create a new game on a fresh copy of `maze`.

    `ghost_count` overrides the maze's own ghost count; `level` sets the
    difficulty (fright time) for the level being started.
    """
    maze = copy.deepcopy(maze)  # eating dots must not change the caller's maze
    if ghost_count is not None:
        maze.metadata.ghosts = max(1, min(16, ghost_count))
    meta = maze.metadata

    hero = Hero(
        row=int(meta.hero_row),
        col=int(meta.hero_col),
    )

    home_row, home_col = maze.nearest_passable(int(meta.ghost_row), int(meta.ghost_col), ghost=True)
    exit_row, exit_col = ghost_start(maze, 0) if meta.ghosts > 1 else (home_row, home_col)
    ghosts: list[Ghost] = []
    for i in range(meta.ghosts):
        row, col = ghost_start(maze, i)
        ghosts.append(
            Ghost(
                row=row,
                col=col,
                home_row=home_row,
                home_col=home_col,
                color_index=i,
                exit_row=exit_row,
                exit_col=exit_col,
            )
        )

    state = GameState(
        maze=maze,
        hero=hero,
        ghosts=ghosts,
        total_dots=maze.dot_count,
        phase=GamePhase.READY,
        speed=speed or SpeedConfig(),
        lives=lives,
        level=level,
        maze_index=maze_index,
        ghost_override=ghost_count,
    )

    _arm_house_timers(state)

    # Start first scatter wave
    if SCATTER_CHASE_WAVES:
        state.wave_timer = SCATTER_CHASE_WAVES[0][0]
        state.in_scatter = True
        for g in ghosts:
            g.make_scatter(state.wave_timer)

    return state


def next_level(state: GameState, mazes: list[Maze]) -> GameState:
    """Start the next level, keeping score and lives. The game never ends
    by running out of mazes: the file's mazes repeat, faster each time.
    """
    level = state.level + 1
    index = next_maze_index(state.maze_index, state.level, mazes)
    factor = level_speed_factor(level) / level_speed_factor(state.level)
    speed = replace(state.speed)
    speed.set_hero_tick(speed.hero_tick / factor)
    fresh = create_game(
        mazes[index], speed=speed, lives=state.lives, ghost_count=state.ghost_override, level=level, maze_index=index
    )
    fresh.score = state.score
    fresh.extra_lives_awarded = set(state.extra_lives_awarded)
    return fresh


def _check_collisions(state: GameState, events: list[str]) -> bool:
    """Resolve hero/ghost overlaps. Returns True if the hero died.

    Scatter ghosts are just as deadly as hunting ones — scatter only
    changes where a ghost is heading.
    """
    for ghost in state.ghosts:
        if ghost.row == state.hero.row and ghost.col == state.hero.col:
            if ghost.state == GhostState.FRIGHTENED:
                ghost.state = GhostState.EYES
                idx = min(state.ghosts_eaten_combo, len(GHOST_SCORE_SEQUENCE) - 1)
                points = GHOST_SCORE_SEQUENCE[idx]
                state.score += points
                state.ghosts_eaten_combo += 1
                events.append(f"eat_ghost:{points}")
            elif ghost.state in (GhostState.HUNTING, GhostState.SCATTER):
                state.lives -= 1
                state.hero.alive = False
                state.phase = GamePhase.DYING
                state.phase_timer = 15
                events.append("death")
                return True
    return False


def tick(state: GameState) -> list[str]:
    """Advance the game by one tick. Returns list of events."""
    events: list[str] = []
    state.tick_number += 1

    if state.phase == GamePhase.READY:
        state.ready_timer -= 1
        if state.ready_timer <= 0:
            state.phase = GamePhase.PLAYING
            events.append("start")
        return events

    if state.phase == GamePhase.DYING:
        state.phase_timer -= 1
        if state.phase_timer <= 0:
            if state.lives > 0:
                _reset_positions(state)
                state.phase = GamePhase.READY
                state.ready_timer = 30
                events.append("respawn")
            else:
                state.phase = GamePhase.GAME_OVER
                events.append("game_over")
        return events

    if state.phase in (GamePhase.WON, GamePhase.GAME_OVER):
        return events

    # ── Playing phase ──

    # Move hero
    state.hero.update(state.maze)

    # Check dot/pellet collection
    collected = state.maze.remove_dot(state.hero.row, state.hero.col)
    if collected == DOT:
        state.score += 10
        state.dots_eaten += 1
        events.append("dot")
    elif collected == PELLET:
        state.score += 50
        state.dots_eaten += 1
        state.ghosts_eaten_combo = 0
        duration = state.seconds_to_ticks(fright_seconds(state.maze, state.level))
        for ghost in state.ghosts:
            ghost.make_frightened(duration)
        events.append("pellet")
    if collected:
        _maybe_show_fruit(state, events)
    _update_fruit(state, events)

    # Hero may have stepped onto a ghost — resolve before ghosts move
    # (also catches hero/ghost swaps that post-move checks would miss).
    if _check_collisions(state, events):
        return events

    # Check win condition
    if state.maze.dot_count <= 0:
        state.phase = GamePhase.WON
        events.append("won")
        return events

    # Update scatter/chase waves
    _update_scatter_chase(state)

    # Move ghosts one cell at a time, checking for a catch after every
    # step so a fast ghost cannot skip over the hero.
    blinky = state.ghosts[0] if state.ghosts else None
    for ghost in state.ghosts:
        ghost.tick_timers()
        if ghost.house_timer > 0:
            ghost.wait_in_house(state.maze, state.tick_number)
            continue
        for _ in range(ghost.steps_due(state.speed.ghost_speed(ghost.state))):
            ghost.step(state.maze, state.hero.row, state.hero.col, state.hero.direction, blinky=blinky)
            if _check_collisions(state, events):
                return events

    # Extra lives: each threshold awards once, however large the jump was.
    for threshold in EXTRA_LIFE_SCORES:
        if state.score >= threshold and threshold not in state.extra_lives_awarded:
            state.extra_lives_awarded.add(threshold)
            state.lives += 1
            events.append("extra_life")

    return events


def _arm_house_timers(state: GameState) -> None:
    """Hold every ghost that starts inside the house, staggered."""
    waiting = 0
    for ghost in state.ghosts:
        ghost.house_row = ghost.row
        inside = (ghost.row, ghost.col) != (ghost.exit_row, ghost.exit_col)
        if inside:
            waiting += 1
        ghost.house_timer = state.seconds_to_ticks(RELEASE_SECONDS * waiting) if inside else 0
        ghost.leaving = False


def _maybe_show_fruit(state: GameState, events: list[str]) -> None:
    """Put the bonus fruit out when the dot count reaches a trigger."""
    for share in FRUIT_DOTS:
        if state.dots_eaten == int(share * state.total_dots) > 0:
            state.fruit_timer = state.seconds_to_ticks(FRUIT_SECONDS * _complexity(state.maze))
            events.append("fruit_appears")


def _update_fruit(state: GameState, events: list[str]) -> None:
    """Eat the fruit if the hero is on it; count its timers down."""
    if state.fruit_score_timer > 0:
        state.fruit_score_timer -= 1
    if state.fruit_timer <= 0:
        return
    if (state.hero.row, state.hero.col) == state.fruit_cell:
        state.fruit_timer = 0
        state.fruit_points = FRUIT_SCORES[fruit_index(state.level)]
        state.fruit_score_timer = state.seconds_to_ticks(FRUIT_SCORE_SHOW_SECONDS)
        state.score += state.fruit_points
        events.append(f"fruit:{state.fruit_points}")
        return
    state.fruit_timer -= 1


def _update_scatter_chase(state: GameState) -> None:
    """Manage scatter/chase wave transitions."""
    if state.wave_index >= len(SCATTER_CHASE_WAVES):
        return  # Permanent chase after all waves

    state.wave_timer -= 1
    if state.wave_timer > 0:
        return

    scatter_dur, chase_dur = SCATTER_CHASE_WAVES[state.wave_index]

    if state.in_scatter:
        # Transition to chase
        state.in_scatter = False
        state.wave_timer = chase_dur
        for g in state.ghosts:
            if g.state == GhostState.SCATTER:
                g.state = GhostState.HUNTING
                g.direction = Direction.NONE  # Allow direction recalc
    else:
        # Transition to scatter (advance to next wave)
        state.wave_index += 1
        if state.wave_index < len(SCATTER_CHASE_WAVES):
            scatter_dur, _ = SCATTER_CHASE_WAVES[state.wave_index]
            state.in_scatter = True
            state.wave_timer = scatter_dur
            for g in state.ghosts:
                if g.state == GhostState.HUNTING:
                    g.make_scatter(scatter_dur)


def _reset_positions(state: GameState) -> None:
    """Reset hero and ghost positions after a death."""
    meta = state.maze.metadata
    state.hero.row = int(meta.hero_row)
    state.hero.col = int(meta.hero_col)
    state.hero.direction = Direction.NONE
    state.hero.next_direction = Direction.NONE
    state.hero.alive = True

    for i, ghost in enumerate(state.ghosts):
        ghost.row, ghost.col = ghost_start(state.maze, i)
        ghost.state = GhostState.HUNTING
        ghost.direction = Direction.UP
        ghost.frightened_timer = 0
        ghost.move_budget = 0.0
    _arm_house_timers(state)
