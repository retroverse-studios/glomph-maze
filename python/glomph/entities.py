"""Game entities: Hero (player) and Ghosts with distinct AI personalities.

Ghost AI based on the original Pac-Man design:
  - Blinky (red):   Directly chases the hero
  - Pinky (pink):   Targets 4 tiles ahead of the hero
  - Inky (cyan):    Uses Blinky's position to calculate ambush point
  - Clyde (orange): Chases when far, scatters when close
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

from .maze import Maze


class Direction(Enum):
    UP = (-1, 0)
    DOWN = (1, 0)
    LEFT = (0, -1)
    RIGHT = (0, 1)
    NONE = (0, 0)


class GhostState(Enum):
    HUNTING = "hunting"
    SCATTER = "scatter"
    FRIGHTENED = "frightened"
    EYES = "eyes"


# Scatter targets — corners of the maze
SCATTER_TARGETS = [
    (0, -2),  # Blinky: top-right (offset from width)
    (0, 2),  # Pinky: top-left
    (-2, -2),  # Inky: bottom-right (offset from height/width)
    (-2, 2),  # Clyde: bottom-left
]


# A ghost never moves more than this many cells in one tick.
MAX_STEPS_PER_TICK = 4.0


def _opposite(d: Direction) -> Direction:
    if d == Direction.UP:
        return Direction.DOWN
    if d == Direction.DOWN:
        return Direction.UP
    if d == Direction.LEFT:
        return Direction.RIGHT
    if d == Direction.RIGHT:
        return Direction.LEFT
    return Direction.NONE


def _distance_sq(r1: int, c1: int, r2: int, c2: int) -> int:
    """Squared Euclidean distance (avoids sqrt)."""
    return (r1 - r2) ** 2 + (c1 - c2) ** 2


@dataclass
class Entity:
    row: int
    col: int

    # Only ghosts may pass through the ghost-house door.
    can_pass_door: ClassVar[bool] = False

    def move(self, direction: Direction, maze: Maze) -> bool:
        """Try to move in a direction. Returns True if moved.

        Both axes wrap when the cell on the far edge is open.
        """
        dr, dc = direction.value
        new_row = (self.row + dr) % maze.height
        new_col = (self.col + dc) % maze.width
        if maze.is_passable(new_row, new_col, ghost=self.can_pass_door):
            self.row = new_row
            self.col = new_col
            return True
        return False


@dataclass
class Hero(Entity):
    direction: Direction = Direction.NONE
    next_direction: Direction = Direction.NONE
    alive: bool = True

    def can_go(self, direction: Direction, maze: Maze) -> bool:
        """True if the hero can leave its cell in this direction.

        A zap cell can always be left the way it points: the hero jumps
        to the matching zap instead of stepping into the next cell.
        """
        dr, dc = direction.value
        if maze.zap_exit(self.row, self.col, dr, dc) is not None:
            return True
        return maze.is_passable((self.row + dr) % maze.height, (self.col + dc) % maze.width)

    def update(self, maze: Maze) -> None:
        """Move hero, trying queued direction first."""
        if self.next_direction != Direction.NONE and self.can_go(self.next_direction, maze):
            self.direction = self.next_direction
            self.next_direction = Direction.NONE

        if self.direction != Direction.NONE:
            dr, dc = self.direction.value
            landing = maze.zap_exit(self.row, self.col, dr, dc)
            if landing is not None:
                self.row, self.col = landing
            else:
                self.move(self.direction, maze)


@dataclass
class Ghost(Entity):
    can_pass_door: ClassVar[bool] = True
    state: GhostState = GhostState.HUNTING
    direction: Direction = Direction.UP
    home_row: int = 0
    home_col: int = 0
    frightened_timer: int = 0
    color_index: int = 0  # 0=Blinky(red), 1=Pinky(pink), 2=Inky(cyan), 3=Clyde(orange)
    move_budget: float = 0.0  # Fraction of a cell owed; see steps_due()
    scatter_timer: int = 0
    # Ghost house: a ghost waits (house_timer ticks), then walks to the
    # exit cell just outside the house before it starts chasing.
    house_timer: int = 0
    leaving: bool = False
    exit_row: int = 0
    exit_col: int = 0
    house_row: int = 0  # where it waits; it bobs one cell from here

    def tick_timers(self) -> None:
        """Count down the frightened/scatter timers. Call once per game tick."""
        if self.state == GhostState.FRIGHTENED:
            self.frightened_timer -= 1
            if self.frightened_timer <= 0:
                self.state = GhostState.HUNTING
        elif self.state == GhostState.SCATTER:
            self.scatter_timer -= 1
            if self.scatter_timer <= 0:
                self.state = GhostState.HUNTING

    def wait_in_house(self, maze: Maze, tick_number: int) -> None:
        """Count down the house timer, bobbing up and down meanwhile."""
        self.house_timer -= 1
        if self.house_timer <= 0:
            self.house_timer = 0
            self.row = self.house_row
            self.leaving = True
            return
        if tick_number % 3:
            return
        for offset in (1, -1):
            r = self.house_row + offset
            if maze.at(r, self.col) not in ("wall", "door"):
                self.row = r if self.row == self.house_row else self.house_row
                return

    def steps_due(self, speed: float) -> int:
        """How many cells to move this tick at `speed` cells per tick.

        Fractions carry over: at 0.85 the ghost moves on most ticks and
        sits out roughly one in seven, so it is a little slower than the
        hero instead of exactly as fast or half as fast.
        """
        self.move_budget += max(0.0, min(speed, MAX_STEPS_PER_TICK))
        steps = int(self.move_budget)
        self.move_budget -= steps
        return steps

    def step(
        self,
        maze: Maze,
        hero_row: int,
        hero_col: int,
        hero_direction: Direction,
        blinky: Ghost | None = None,
    ) -> None:
        """Move one cell according to the ghost's state and personality."""
        if self.leaving and self.state != GhostState.EYES:
            if not self._move_along_path(maze, self.exit_row, self.exit_col):
                self.leaving = False  # exit unreachable: just roam
            if (self.row, self.col) == (self.exit_row, self.exit_col):
                self.leaving = False

        elif self.state == GhostState.FRIGHTENED:
            self._move_random(maze)

        elif self.state == GhostState.EYES:
            if not self._move_along_path(maze, self.home_row, self.home_col):
                self._move_toward(maze, self.home_row, self.home_col)
            if self.row == self.home_row and self.col == self.home_col:
                self.state = GhostState.HUNTING
                self.move_budget = 0.0  # no leftover eyes-speed steps
                self.leaving = (self.row, self.col) != (self.exit_row, self.exit_col)

        elif self.state == GhostState.SCATTER:
            sr, sc = SCATTER_TARGETS[self.color_index % 4]
            target_r = sr if sr >= 0 else maze.height + sr
            target_c = sc if sc >= 0 else maze.width + sc
            self._move_toward(maze, target_r, target_c)

        else:
            # HUNTING — each ghost has a unique targeting strategy
            target_r, target_c = self._get_chase_target(maze, hero_row, hero_col, hero_direction, blinky)
            self._move_toward(maze, target_r, target_c)

    def _get_chase_target(
        self,
        maze: Maze,
        hero_row: int,
        hero_col: int,
        hero_direction: Direction,
        blinky: Ghost | None,
    ) -> tuple[int, int]:
        """Get target position based on ghost personality."""
        if self.color_index == 0:
            # Blinky (red): Direct chase — always targets hero's current position
            return hero_row, hero_col

        elif self.color_index == 1:
            # Pinky (pink): Ambush — targets 4 tiles ahead of hero
            dr, dc = hero_direction.value
            return max(0, min(maze.height - 1, hero_row + dr * 4)), (hero_col + dc * 4) % maze.width

        elif self.color_index == 2:
            # Inky (cyan): Flanking — uses vector from Blinky to 2-ahead-of-hero, doubled
            if blinky:
                dr, dc = hero_direction.value
                pivot_r = max(0, min(maze.height - 1, hero_row + dr * 2))
                pivot_c = (hero_col + dc * 2) % maze.width
                # Double the vector from Blinky to the pivot
                target_r = max(0, min(maze.height - 1, 2 * pivot_r - blinky.row))
                target_c = (2 * pivot_c - blinky.col) % maze.width
                return target_r, target_c
            return hero_row, hero_col

        else:
            # Clyde (orange): Shy — chases when far (>8 tiles), scatters when close
            dist = _distance_sq(self.row, self.col, hero_row, hero_col)
            if dist > 64:  # 8^2
                return hero_row, hero_col
            # Scatter to home corner
            sr, sc = SCATTER_TARGETS[self.color_index % 4]
            return (
                sr if sr >= 0 else maze.height + sr,
                sc if sc >= 0 else maze.width + sc,
            )

    def make_frightened(self, duration: int) -> None:
        """Enter frightened state (power pellet eaten)."""
        if self.state != GhostState.EYES:
            self.state = GhostState.FRIGHTENED
            self.frightened_timer = duration
            # Reverse direction on becoming frightened
            self.direction = _opposite(self.direction)

    def make_scatter(self, duration: int) -> None:
        """Enter scatter mode (ghosts retreat to corners)."""
        if self.state == GhostState.HUNTING:
            self.state = GhostState.SCATTER
            self.scatter_timer = duration
            self.direction = _opposite(self.direction)

    def _move_toward(self, maze: Maze, target_row: int, target_col: int) -> None:
        """Move toward a target, avoiding reversals (classic Pac-Man pathfinding)."""
        opposite = _opposite(self.direction)
        candidates: list[tuple[Direction, int]] = []

        for d in (Direction.UP, Direction.LEFT, Direction.DOWN, Direction.RIGHT):
            if d == opposite:
                continue
            dr, dc = d.value
            new_row = (self.row + dr) % maze.height
            new_col = (self.col + dc) % maze.width
            if maze.is_passable(new_row, new_col, ghost=True):
                dist = _distance_sq(new_row, new_col, target_row, target_col)
                candidates.append((d, dist))

        if not candidates:
            # Dead end — must reverse
            candidates.append((opposite, 0))

        # Choose direction closest to target (tie-break: UP > LEFT > DOWN > RIGHT)
        candidates.sort(key=lambda x: x[1])
        chosen = candidates[0][0]
        self.direction = chosen
        self.move(chosen, maze)

    def _move_along_path(self, maze: Maze, target_row: int, target_col: int) -> bool:
        """Take the first step of a shortest path to the target.

        Used where the classic greedy steering can get lost: leaving
        oddly shaped ghost houses, and eyes finding their way home.
        Returns False if the target cannot be reached.
        """
        start = (self.row, self.col)
        target = (target_row, target_col)
        if start == target:
            return True
        first: dict[tuple[int, int], Direction] = {}
        frontier = [start]
        seen = {start}
        while frontier:
            nxt: list[tuple[int, int]] = []
            for r, c in frontier:
                for d in (Direction.UP, Direction.LEFT, Direction.DOWN, Direction.RIGHT):
                    dr, dc = d.value
                    cell = ((r + dr) % maze.height, (c + dc) % maze.width)
                    if cell in seen or not maze.is_passable(*cell, ghost=True):
                        continue
                    seen.add(cell)
                    first[cell] = first.get((r, c), d)
                    if cell == target:
                        self.direction = first[cell]
                        self.move(self.direction, maze)
                        return True
                    nxt.append(cell)
            frontier = nxt
        return False

    def _move_random(self, maze: Maze) -> None:
        """Move in a random valid direction, avoiding reversals."""
        opposite = _opposite(self.direction)
        options = []

        for d in (Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT):
            if d == opposite:
                continue
            dr, dc = d.value
            new_row = (self.row + dr) % maze.height
            new_col = (self.col + dc) % maze.width
            if maze.is_passable(new_row, new_col, ghost=True):
                options.append(d)

        if not options:
            options = [opposite]

        chosen = random.choice(options)
        self.direction = chosen
        self.move(chosen, maze)
