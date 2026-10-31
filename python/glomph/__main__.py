"""Glomph Maze entry point.

Usage:
    python -m glomph                     # Play with default maze
    python -m glomph path/to/maze.txt    # Play with specific maze
    python -m glomph --list              # List available mazes
    python -m glomph --speed slow        # Play at slower speed
"""

from __future__ import annotations

import argparse
import contextlib
import curses
import sys
import time
from pathlib import Path

from . import __version__
from .entities import Direction
from .game import GamePhase, GameState, SpeedConfig, create_game, next_level, tick
from .maze import Maze, find_mazes, load_maze
from .renderer import init_colors, render
from .sound import SoundEngine

SPEED_PRESETS = {
    "slow": SpeedConfig.slow,
    "normal": SpeedConfig.normal,
    "fast": SpeedConfig.fast,
}


def find_assets_dir() -> Path:
    """Locate the directory containing a `mazes/` subdirectory.

    Order: $GLOMPH_ASSETS, mazes bundled inside the installed package,
    an `assets/` tree in any parent of this file (source checkout), the
    current directory, then the checkout default.
    """
    import os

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


def game_loop(stdscr: curses.window, state: GameState, sound: SoundEngine, levels: list[Maze]) -> int:
    """Main game loop. Returns final score."""
    stdscr.nodelay(True)
    stdscr.keypad(True)
    curses.curs_set(0)
    init_colors()

    paused = False
    last_tick = time.monotonic()

    while True:
        now = time.monotonic()

        # Input — drain all pending keys
        key = -1
        while True:
            try:
                k = stdscr.getch()
            except curses.error:
                break
            if k == -1:
                break
            key = k  # Keep the last key pressed

        if key == ord("q") or key == ord("Q"):
            return state.score

        if key == ord("p") or key == ord("P"):
            paused = not paused
            if paused:
                render(stdscr, state)
                max_y, max_x = stdscr.getmaxyx()
                msg = " PAUSED - P to resume, Q to quit "
                with contextlib.suppress(curses.error):
                    stdscr.addstr(
                        max_y // 2,
                        (max_x - len(msg)) // 2,
                        msg,
                        curses.A_REVERSE | curses.A_BOLD,
                    )
                stdscr.refresh()
            continue

        if paused:
            time.sleep(0.05)
            continue

        # Speed controls
        if key == ord("+") or key == ord("="):
            state.speed.hero_tick = max(0.04, state.speed.hero_tick - 0.02)
        elif key == ord("-") or key == ord("_"):
            state.speed.hero_tick = min(0.30, state.speed.hero_tick + 0.02)

        # Direction input
        if key == curses.KEY_UP or key == ord("k") or key == ord("w"):
            state.hero.next_direction = Direction.UP
        elif key == curses.KEY_DOWN or key == ord("j") or key == ord("s"):
            state.hero.next_direction = Direction.DOWN
        elif key == curses.KEY_LEFT or key == ord("h") or key == ord("a"):
            state.hero.next_direction = Direction.LEFT
        elif key == curses.KEY_RIGHT or key == ord("l") or key == ord("d"):
            state.hero.next_direction = Direction.RIGHT

        # Tick at the configured rate
        elapsed = now - last_tick
        if elapsed < state.tick_rate:
            time.sleep(0.01)  # Small sleep to avoid busy-wait
            continue

        last_tick = now

        # Update
        events = tick(state)

        # Sound
        for event in events:
            base_event = event.split(":")[0]
            sound.play(base_event)

        # Terminal states
        if state.phase == GamePhase.GAME_OVER:
            render(stdscr, state)
            sound.play("death")
            stdscr.nodelay(False)
            stdscr.getch()
            return state.score

        if state.phase == GamePhase.WON:
            render(stdscr, state)
            sound.play("won")
            stdscr.nodelay(False)
            stdscr.getch()
            if state.level < len(levels):
                state = next_level(state, levels)
                stdscr.nodelay(True)
                sound.play("start")
                continue
            return state.score

        # Render
        render(stdscr, state)


def run(stdscr: curses.window, levels: list[Maze], speed: SpeedConfig, sound: SoundEngine) -> int:
    """Run the game over already-loaded levels."""
    state = create_game(levels[0], speed=speed)
    sound.play("start")
    return game_loop(stdscr, state, sound, levels)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="glomph",
        description="Glomph Maze - Terminal Pac-Man",
    )
    parser.add_argument("maze", nargs="?", help="Maze name or path (default: first available)")
    parser.add_argument("--list", action="store_true", help="List available mazes")
    parser.add_argument(
        "--speed",
        choices=["slow", "normal", "fast"],
        default="normal",
        help="Game speed preset (default: normal). Use +/- in-game to fine-tune.",
    )
    parser.add_argument("--no-sound", action="store_true", help="Disable sound effects")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args()

    assets_dir = find_assets_dir()

    if args.list:
        list_mazes(assets_dir)
        return

    if args.maze:
        maze_path = Path(args.maze)
        if not maze_path.exists():
            maze_path = assets_dir / "mazes" / f"{args.maze}.txt"
    else:
        mazes = find_mazes(assets_dir)
        if not mazes:
            print(f"No mazes found in {assets_dir / 'mazes'}", file=sys.stderr)
            sys.exit(1)
        maze_path = mazes[0]

    if not maze_path.exists():
        print(f"Maze not found: {maze_path}", file=sys.stderr)
        sys.exit(1)

    try:
        levels = load_maze(maze_path)
    except (ValueError, OSError) as e:
        print(f"Error loading maze: {e}", file=sys.stderr)
        sys.exit(1)
    if not levels:
        print(f"No levels found in {maze_path}", file=sys.stderr)
        sys.exit(1)

    speed = SPEED_PRESETS[args.speed]()
    sound = SoundEngine(enabled=not args.no_sound)

    print(f"Loading {maze_path.stem}... (speed: {args.speed}, +/- to adjust in-game)")

    score = curses.wrapper(lambda stdscr: run(stdscr, levels, speed, sound))
    print(f"\nFinal score: {score}")


if __name__ == "__main__":
    main()
