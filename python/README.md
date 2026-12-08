# Glomph Maze (Python)

Terminal Pac-Man in Python. This is the primary version of Glomph Maze
now. It plays the same maze files as the legacy C build at the
repository root.

## Install and run

From this directory, with a project-local environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
glomph --list        # available mazes
glomph               # play (arrow keys / WASD / HJKL, P pause, Q quit)
```

The shipped mazes are bundled into the installed package. To play mazes
from somewhere else, point `GLOMPH_ASSETS` at a directory containing a
`mazes/` subdirectory, or pass a maze file path directly:
`glomph path/to/maze.txt`.

Optional synthesized sound (falls back to terminal beeps without it):

```bash
pip install -e ".[sound]"
```

Multi-level maze files play level after level, keeping score and lives.

Maze files are read by the same rules as the C engine: per-level start
positions, multi-line headers, zap (teleport) cells, the header's ghost
count, and edges that wrap wherever both sides are open. The test suite
checks that every dot in every shipped level can be reached. Six levels
are sealed off in the maze files themselves and are listed in
`tests/test_maze.py`.

## Development

```bash
pip install -e ".[dev]"
pytest -q
ruff check glomph tests
mypy glomph
```
