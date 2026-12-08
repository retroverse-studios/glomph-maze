"""Autopilot for demo mode: steers the hero like a cautious player.

Each tick it looks for the nearest thing worth eating (a frightened
ghost close by, the bonus fruit, a dot or a pellet) along a route that
keeps clear of dangerous ghosts, and heads that way. If every route is
blocked it runs to the open cell furthest from the ghosts.
"""

from __future__ import annotations

from collections.abc import Iterator

from .entities import Direction, GhostState
from .game import GameState
from .maze import DOT, PELLET, Maze

Cell = tuple[int, int]
DIRECTIONS = (Direction.UP, Direction.LEFT, Direction.DOWN, Direction.RIGHT)
DANGER_RADIUS = 2  # never path through cells this close to a hunting ghost
HUNT_RADIUS = 8  # chase a frightened ghost only if it is this close
HUNT_MIN_TICKS = 10  # ... and has this long left before it recovers


def hero_moves(maze: Maze, cell: Cell) -> Iterator[tuple[Direction, Cell]]:
    """Cells the hero can reach in one move, zaps included."""
    r, c = cell
    for d in DIRECTIONS:
        dr, dc = d.value
        landing = maze.zap_exit(r, c, dr, dc)
        if landing is not None:
            yield d, landing
            continue
        nxt = ((r + dr) % maze.height, (c + dc) % maze.width)
        if maze.is_passable(*nxt):
            yield d, nxt


def ghost_distances(state: GameState) -> dict[Cell, int]:
    """Steps from the nearest dangerous ghost to every cell it can reach."""
    maze = state.maze
    frontier = [
        (g.row, g.col)
        for g in state.ghosts
        if g.state in (GhostState.HUNTING, GhostState.SCATTER) and g.house_timer == 0
    ]
    dist = {cell: 0 for cell in frontier}
    step = 0
    while frontier:
        step += 1
        nxt = []
        for r, c in frontier:
            for d in DIRECTIONS:
                dr, dc = d.value
                cell = ((r + dr) % maze.height, (c + dc) % maze.width)
                if cell not in dist and maze.is_passable(*cell, ghost=True):
                    dist[cell] = step
                    nxt.append(cell)
        frontier = nxt
    return dist


def choose_direction(state: GameState) -> Direction:
    """The direction the autopilot wants the hero to take next."""
    maze = state.maze
    start = (state.hero.row, state.hero.col)
    danger = ghost_distances(state)

    prey = {
        (g.row, g.col)
        for g in state.ghosts
        if g.state == GhostState.FRIGHTENED and g.frightened_timer >= HUNT_MIN_TICKS
    }
    fruit = state.fruit_cell if state.fruit_timer > 0 else None

    def worth_eating(cell: Cell, steps: int) -> bool:
        if cell in prey and steps <= HUNT_RADIUS:
            return True
        return cell == fruit or maze.at(*cell) in (DOT, PELLET)

    # Breadth-first search for the nearest food along a safe route.
    first: dict[Cell, Direction] = {}
    frontier = [start]
    seen = {start}
    steps = 0
    while frontier:
        steps += 1
        nxt = []
        for cell in frontier:
            for d, to in hero_moves(maze, cell):
                if to in seen or danger.get(to, 99) <= DANGER_RADIUS:
                    continue
                seen.add(to)
                first[to] = first.get(cell, d)
                if worth_eating(to, steps):
                    return first[to]
                nxt.append(to)
        frontier = nxt

    # Nowhere safe to go: step to whichever neighbour is furthest from danger.
    options = list(hero_moves(maze, start))
    if not options:
        return Direction.NONE
    return max(options, key=lambda option: danger.get(option[1], 99))[0]
