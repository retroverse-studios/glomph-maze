"""Glomph Maze entry point.

Usage:
    glomph                     # Play MyMan's default maze
    glomph pac                 # Play a shipped maze by name
    glomph path/to/maze.txt    # Play a maze file
    glomph --list              # List available mazes
    glomph --credits           # Credits and licence
    glomph --demo              # Watch the game play itself
"""

from __future__ import annotations

import argparse
import contextlib
import curses
import os
import sys
import time
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path

from . import CREDITS, CREDITS_SHORT, __version__
from .autopilot import choose_direction
from .cutscenes import FPS, scene_for_level
from .entities import Direction
from .game import GamePhase, GameState, SpeedConfig, create_game, is_intermission_level, next_level, tick
from .maze import Maze, find_mazes, load_maze
from .renderer import HELP_LINES, SIZES, View, init_colors, render, render_cutscene, render_title, stage_width
from .scores import best_score, high_scores, record_score, scores_path
from .sound import SoundEngine
from .tiles import load_tilesets

DEFAULT_MAZE = "maze"  # MyMan's own default layout
TITLE_IDLE_SECONDS = 10  # idle this long on the title screen and the demo starts
DEMO_SECONDS = 60  # a demo game runs at most this long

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
    return package_dir.parent / "assets"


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


# The screens below are generators: each `yield` hands back how many
# seconds to wait before the next frame. The terminal sleeps for that
# long (see drive()); the browser build schedules the next frame with a
# timer instead, so the same code runs in both without blocking.
Frames = Generator[float, None, None]


def drive(frames: Generator[float, None, object]) -> None:
    """Run a screen generator in the terminal, sleeping between frames."""
    for delay in frames:
        time.sleep(delay)


def read_keys(stdscr: curses.window) -> list[int]:
    """Every key waiting in the input buffer."""
    keys = []
    while True:
        try:
            key = stdscr.getch()
        except curses.error:
            break
        if key == -1:
            break
        keys.append(key)
    return keys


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
        sizes = [s for s in SIZES if s in ("auto", "small", "tiny") or s in view.tilesets]
        view.size = sizes[(sizes.index(view.size) + 1) % len(sizes)] if view.size in sizes else "auto"
    elif key in (ord("r"), ord("R"), 12):  # R or Ctrl-L: redraw
        stdscr.clear()
    elif key in (ord("+"), ord("=")):
        state.speed.set_hero_tick(state.speed.hero_tick - 0.02)
    elif key in (ord("-"), ord("_")):
        state.speed.set_hero_tick(state.speed.hero_tick + 0.02)
    elif key in MOVE_KEYS and not view.overlay:
        state.hero.next_direction = MOVE_KEYS[key]
    return True


def play_cutscene(stdscr: curses.window, view: View, level: int) -> Frames:
    """Show the scene that follows `level`; any key skips it."""
    scene = scene_for_level(level)
    curses.flushinp()
    start = time.monotonic()
    while True:
        frame = int((time.monotonic() - start) * FPS)
        if frame >= scene.frames or read_keys(stdscr):
            return
        width = stage_width(stdscr.getmaxyx()[1])
        render_cutscene(stdscr, view, scene.title, scene.draw(frame, width))
        yield 1 / FPS / 2


def game_loop(
    stdscr: curses.window,
    state: GameState,
    sound: SoundEngine,
    levels: list[Maze],
    view: View,
    *,
    demo: bool = False,
) -> Generator[float, None, tuple[GameState, str]]:
    """Run one game. Returns the final state and how it ended: "quit",
    "game_over", or, in demo mode, "interrupted" (a key) or "timeout".
    """
    last_tick = time.monotonic()
    demo_end = last_tick + DEMO_SECONDS

    while True:
        # Act on every pending key, so a quick turn is not lost.
        for key in read_keys(stdscr):
            if demo:
                return state, "quit" if key in (ord("q"), ord("Q")) else "interrupted"
            if not handle_key(key, state, sound, view, stdscr):
                return state, "quit"

        if view.overlay:
            render(stdscr, state, view)
            yield 0.05
            last_tick = time.monotonic()
            continue

        now = time.monotonic()
        if demo and now > demo_end:
            return state, "timeout"
        if now - last_tick < state.tick_rate:
            yield min(0.01, state.tick_rate - (now - last_tick))
            continue
        last_tick = now

        if demo and state.phase == GamePhase.PLAYING:
            state.hero.next_direction = choose_direction(state)
        for event in tick(state):
            if not demo:
                sound.play(event)

        if state.phase == GamePhase.GAME_OVER:
            render(stdscr, state, view)
            yield 1.0 if demo else 2.0
            curses.flushinp()
            return state, "game_over"

        if state.phase == GamePhase.WON:
            render(stdscr, state, view)
            yield 1.5
            curses.flushinp()
            if not demo and is_intermission_level(state.level):
                yield from play_cutscene(stdscr, view, state.level)
            # Mazes repeat when the file runs out, faster each time.
            state = next_level(state, levels)
            if not demo:
                sound.play("start")
            last_tick = time.monotonic()
            continue

        render(stdscr, state, view)
        yield 0


def title_screen(stdscr: curses.window, view: View, about: str) -> Generator[float, None, str]:
    """Wait on the title screen. Returns "play", "demo" (idle) or "quit"."""
    start = time.monotonic()
    curses.flushinp()
    while True:
        elapsed = time.monotonic() - start
        if elapsed > TITLE_IDLE_SECONDS:
            return "demo"
        for key in read_keys(stdscr):
            if key in (ord("q"), ord("Q")):
                return "quit"
            if key == ord("?"):
                view.overlay = "help"
                continue
            if view.overlay:
                view.overlay = None
                start = time.monotonic()
                continue
            return "play"
        if view.overlay == "help":
            stdscr.erase()
            max_y, max_x = stdscr.getmaxyx()
            for i, line in enumerate(["KEYS", "", *HELP_LINES, "", "Any key to return"]):
                with contextlib.suppress(curses.error):  # tiny terminal
                    stdscr.addstr(max(0, (max_y - 14) // 2) + i, max(0, (max_x - 28) // 2), line[: max_x - 1])
            stdscr.refresh()
        else:
            render_title(stdscr, view, int(elapsed * 8), about)
        yield 0.05


@dataclass
class Session:
    """Settings for every game started from the title screen."""

    levels: list[Maze]
    maze_name: str
    speed: str
    lives: int
    ghosts: int | None
    results: list[tuple[int, int, int | None]] = field(default_factory=list)  # score, level, place

    def new_game(self) -> GameState:
        return create_game(self.levels[0], speed=SPEED_PRESETS[self.speed](), lives=self.lives, ghost_count=self.ghosts)


def run_session(stdscr: curses.window, session: Session, sound: SoundEngine, view: View, start_demo: bool) -> Frames:
    """Title screen, games and demos until the player quits."""
    stdscr.nodelay(True)
    stdscr.keypad(True)
    curses.curs_set(0)
    init_colors()
    about = session.levels[0].metadata.about
    choice = "demo" if start_demo else "title"

    while True:
        if choice == "title":
            choice = yield from title_screen(stdscr, view, about)
        if choice == "quit":
            return
        if choice == "demo":
            _, ended = yield from game_loop(stdscr, session.new_game(), sound, session.levels, view, demo=True)
            choice = {"quit": "quit", "interrupted": "play"}.get(ended, "title")
            continue

        # A real game.
        sound.play("start")
        view.overlay = None
        final, ended = yield from game_loop(stdscr, session.new_game(), sound, session.levels, view)
        place = record_score(session.maze_name, final.score, final.level)
        session.results.append((final.score, final.level, place))
        view.best = max(view.best, final.score)
        choice = "quit" if ended == "quit" else "title"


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
        "--size", choices=SIZES, default="auto", help=(
            "cell size: large and huge use MyMan's tile art and scroll if needed;"
            " small is two columns per cell, tiny one"
        )
    )
    parser.add_argument("--no-color", action="store_true", help="play without colour")
    parser.add_argument("--no-sound", action="store_true", help="disable sound effects")
    parser.add_argument("--demo", action="store_true", help="start with the self-playing demo")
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

    sound = SoundEngine(enabled=not args.no_sound)
    view = View(
        size=args.size,
        use_color=not args.no_color,
        best=best_score(maze_path.stem),
        sound_on=sound.enabled,
        maze_name=maze_path.stem,
        level_count=len(levels),
        credits=CREDITS_SHORT,
        tilesets=load_tilesets(find_assets_dir()),
    )
    session = Session(levels, maze_path.stem, args.speed, args.lives, args.ghosts)

    def run(stdscr: curses.window) -> None:
        if hasattr(curses, "set_escdelay"):
            curses.set_escdelay(25)  # make Esc respond at once
        drive(run_session(stdscr, session, sound, view, start_demo=args.demo))

    curses.wrapper(run)
    for score, level, place in session.results:
        note = " - new high score!" if place == 1 else f" - number {place} on the table" if place else ""
        print(f"Score {score} (level {level}){note}")
    if any(place for _, _, place in session.results):
        print(f"High scores are saved in {scores_path()}")


if __name__ == "__main__":
    main()
