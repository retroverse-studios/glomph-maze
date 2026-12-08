"""Glomph Maze entry point.

Usage:
    glomph                     # Play MyMan's default maze
    glomph pac                 # Play a shipped maze by name
    glomph path/to/maze.txt    # Play a maze file
    glomph --list              # List available mazes
    glomph --credits           # Credits and licence
"""

from __future__ import annotations

import argparse
import curses
import os
import sys
import time
from pathlib import Path

from . import CREDITS, CREDITS_SHORT, __version__
from .entities import Direction
from .game import GamePhase, GameState, SpeedConfig, create_game, next_level, tick
from .maze import Maze, find_mazes, load_maze
from .renderer import SIZES, View, init_colors, render
from .scores import best_score, high_scores, record_score, scores_path
from .sound import SoundEngine

DEFAULT_MAZE = "maze"  # MyMan's own default layout

SPEED_PRESETS = {
    "slow": SpeedConfig.slow,
    "normal": SpeedConfig.normal,
    "fast": SpeedConfig.fast,
}

MOVE_KEYS = {
    curses.KEY_UP: Direction.UP,
    curses.KEY_DOWN: Direction.DOWN,
    curses.KEY_LEFT: Direction.LEFT,
    curses.KEY_RIGHT: Direction.RIGHT,
    **{ord(k): Direction.UP for k in "wWkK8"},
    **{ord(k): Direction.DOWN for k in "sSjJ2"},
    **{ord(k): Direction.LEFT for k in "aAhH4"},
    **{ord(k): Direction.RIGHT for k in "dDlL6"},
}
ESC = 27


def find_assets_dir() -> Path:
    """Locate the directory containing a `mazes/` subdirectory.

    Order: $GLOMPH_ASSETS, mazes bundled inside the installed package,
    an `assets/` tree in any parent of this file (source checkout), the
    current directory, then the checkout default.
    """
    env = os.environ.get("GLOMPH_ASSETS")
    if env and (Path(env) / "mazes").is_dir():
        return Path(env)
    package_dir = Path(__file__).parent
    if (package_dir / "mazes").is_dir():
        return package_dir
    for parent in package_dir.parents:
        if (parent / "assets" / "mazes").is_dir():
            return parent / "assets"
    cwd_assets = Path.cwd() / "assets"
    if (cwd_assets / "mazes").is_dir():
        return cwd_assets
    return package_dir.parent.parent / "assets"


def list_mazes(assets_dir: Path) -> None:
    """Print available mazes."""
    mazes = find_mazes(assets_dir)
    if not mazes:
        print(f"No mazes found in {assets_dir / 'mazes'}")
        return

    print(f"Available mazes ({len(mazes)}):\n")
    for maze_path in mazes:
        try:
            levels = load_maze(maze_path)
            if levels:
                m = levels[0]
                about = m.metadata.about[:55] if m.metadata.about else ""
                dims = f"{m.width:>2}x{m.height:<2}  {len(levels):>2} lvl  {m.dot_count:>3} dots"
                print(f"  {maze_path.stem:<16} {dims}  {about}")
        except (ValueError, IndexError):
            print(f"  {maze_path.stem:<16} (parse error)")


def print_scores(maze: str) -> None:
    table = high_scores(maze)
    if not table:
        print(f"No high scores yet for {maze}.")
        return
    print(f"High scores for {maze}:\n")
    for place, s in enumerate(table, start=1):
        print(f"  {place:>2}. {s.score:>7}  level {s.level:<3} {s.day}")


def wait_for_key(stdscr: curses.window) -> int:
    stdscr.nodelay(False)
    key = stdscr.getch()
    stdscr.nodelay(True)
    return key


def handle_key(key: int, state: GameState, sound: SoundEngine, view: View, stdscr: curses.window) -> bool:
    """Act on one key press. Returns False when the player quits."""
    if view.overlay in ("help", "info"):
        view.overlay = None  # any key closes an information page
        return True
    if key in (ord("q"), ord("Q")):
        return False
    if key in (ord("p"), ord("P"), ESC):
        view.overlay = None if view.overlay == "paused" else "paused"
    elif key == ord("?"):
        view.overlay = "help"
    elif key == ord("!"):
        view.overlay = "info"
    elif key in (ord("m"), ord("M")):
        sound.enabled = not sound.enabled
        view.sound_on = sound.enabled
    elif key in (ord("c"), ord("C")):
        view.use_color = not view.use_color
    elif key in (ord("z"), ord("Z")):
        view.size = SIZES[(SIZES.index(view.size) + 1) % len(SIZES)]
    elif key in (ord("r"), ord("R"), 12):  # R or Ctrl-L: redraw
        stdscr.clear()
    elif key in (ord("+"), ord("=")):
        state.speed.set_hero_tick(state.speed.hero_tick - 0.02)
    elif key in (ord("-"), ord("_")):
        state.speed.set_hero_tick(state.speed.hero_tick + 0.02)
    elif key in MOVE_KEYS and not view.overlay:
        state.hero.next_direction = MOVE_KEYS[key]
    return True


def game_loop(stdscr: curses.window, state: GameState, sound: SoundEngine, levels: list[Maze], view: View) -> GameState:
    """Main game loop. Returns the final state."""
    stdscr.nodelay(True)
    stdscr.keypad(True)
    curses.curs_set(0)
    init_colors()

    last_tick = time.monotonic()

    while True:
        # Act on every pending key, so a quick turn is not lost.
        while True:
            try:
                key = stdscr.getch()
            except curses.error:
                break
            if key == -1:
                break
            if not handle_key(key, state, sound, view, stdscr):
                return state

        if view.overlay:
            render(stdscr, state, view)
            time.sleep(0.05)
            last_tick = time.monotonic()
            continue

        now = time.monotonic()
        if now - last_tick < state.tick_rate:
            time.sleep(0.01)  # Small sleep to avoid busy-wait
            continue
        last_tick = now

        for event in tick(state):
            sound.play(event)

        if state.phase == GamePhase.GAME_OVER:
            render(stdscr, state, view)
            time.sleep(1.0)
            curses.flushinp()
            wait_for_key(stdscr)
            return state

        if state.phase == GamePhase.WON:
            render(stdscr, state, view)
            time.sleep(1.5)
            curses.flushinp()
            # Mazes repeat when the file runs out, faster each time.
            state = next_level(state, levels)
            sound.play("start")
            last_tick = time.monotonic()
            continue

        render(stdscr, state, view)


def resolve_maze(name: str | None, assets_dir: Path) -> Path:
    if name:
        path = Path(name)
        return path if path.exists() else assets_dir / "mazes" / f"{name}.txt"
    default = assets_dir / "mazes" / f"{DEFAULT_MAZE}.txt"
    if default.exists():
        return default
    mazes = find_mazes(assets_dir)
    if not mazes:
        print(f"No mazes found in {assets_dir / 'mazes'}", file=sys.stderr)
        sys.exit(1)
    return mazes[0]


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="glomph",
        description="Glomph Maze - a terminal maze-chase game, based on MyMan.",
        epilog="In-game keys: arrows/WASD/HJKL move, P pause, ? help, Q quit.",
    )
    parser.add_argument("maze", nargs="?", help=f"maze name or file (default: {DEFAULT_MAZE})")
    parser.add_argument("--list", action="store_true", help="list available mazes")
    parser.add_argument(
        "--speed",
        choices=list(SPEED_PRESETS),
        default="normal",
        help="game speed preset (default: normal); +/- adjusts in game",
    )
    parser.add_argument("--lives", type=int, default=3, metavar="N", help="lives to start with (default: 3)")
    parser.add_argument("--ghosts", type=int, metavar="N", help="number of ghosts, 1-16 (default: the maze's own)")
    parser.add_argument(
        "--size", choices=SIZES, default="auto", help="cell size: small is two columns per cell, tiny is one"
    )
    parser.add_argument("--no-color", action="store_true", help="play without colour")
    parser.add_argument("--no-sound", action="store_true", help="disable sound effects")
    parser.add_argument("--scores", action="store_true", help="show high scores for the maze and exit")
    parser.add_argument("--credits", action="store_true", help="show credits and licence and exit")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args()

    if args.credits:
        print(CREDITS)
        return

    assets_dir = find_assets_dir()
    if args.list:
        list_mazes(assets_dir)
        return

    maze_path = resolve_maze(args.maze, assets_dir)
    if not maze_path.exists():
        print(f"Maze not found: {maze_path}", file=sys.stderr)
        sys.exit(1)
    if args.scores:
        print_scores(maze_path.stem)
        return
    if args.lives < 1 or (args.ghosts is not None and not 1 <= args.ghosts <= 16):
        parser.error("--lives must be at least 1 and --ghosts between 1 and 16")

    try:
        levels = load_maze(maze_path)
    except (ValueError, OSError) as e:
        print(f"Error loading maze: {e}", file=sys.stderr)
        sys.exit(1)

    speed = SPEED_PRESETS[args.speed]()
    sound = SoundEngine(enabled=not args.no_sound)
    view = View(
        size=args.size,
        use_color=not args.no_color,
        best=best_score(maze_path.stem),
        sound_on=sound.enabled,
        maze_name=maze_path.stem,
        level_count=len(levels),
        credits=CREDITS_SHORT,
    )
    state = create_game(levels[0], speed=speed, lives=args.lives, ghost_count=args.ghosts)

    def run(stdscr: curses.window) -> GameState:
        if hasattr(curses, "set_escdelay"):
            curses.set_escdelay(25)  # make Esc respond at once
        sound.play("start")
        return game_loop(stdscr, state, sound, levels, view)

    final = curses.wrapper(run)
    print(f"\nFinal score: {final.score}  (level {final.level})")
    place = record_score(maze_path.stem, final.score, final.level)
    if place == 1:
        print(f"New high score for {maze_path.stem}!")
    elif place:
        print(f"Number {place} on the {maze_path.stem} high-score table ({scores_path()}).")


if __name__ == "__main__":
    main()
