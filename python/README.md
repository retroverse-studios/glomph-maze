# Glomph Maze (Python)

A terminal maze-chase game in the style of Pac-Man, rewritten in Python
from [MyMan](https://sourceforge.net/projects/myman/). This is the main
version of Glomph Maze. It plays all of MyMan's maze files.

## Install and run

From this directory, with a project-local environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
glomph               # play MyMan's default maze
glomph --list        # available mazes
glomph pac           # play a maze by name
```

Optional synthesized sound (falls back to terminal beeps without it):

```bash
pip install -e ".[sound]"
```

## Options

| Option | Effect |
|---|---|
| `maze` | maze name or path to a maze file (default: `maze`) |
| `--speed slow\|normal\|fast` | starting speed; `+`/`-` adjust it in game |
| `--lives N` | lives to start with (default 3) |
| `--ghosts N` | number of ghosts, 1-16 (default: the maze's own) |
| `--size auto\|small\|tiny` | two columns per cell, or one; auto picks what fits |
| `--no-color`, `--no-sound` | play in monochrome or silently |
| `--scores` | show the maze's high-score table |
| `--credits` | credits and licence |

## Keys

| Key | Action |
|---|---|
| Arrows, WASD, HJKL | move |
| P or Esc | pause |
| `+` / `-` | game speed |
| M | sound on/off |
| C | colour on/off |
| Z | cycle cell size |
| `!` | maze information |
| `?` | help |
| Q | quit |

## How a game runs

Each level ends when every dot and power pellet is eaten. Multi-level
maze files play level after level, and when a file runs out its mazes
repeat (from the header's `FLIP_TO` maze), so a game only ends when the
lives do. Following MyMan, each level runs 0.6% faster than the last,
and frightened time starts at 7 seconds and drops by a second a level.
Bonus fruit appears twice a level, worth 100 to 5000 points.

High scores are saved per maze in `~/.local/share/glomph/scores.json`
(or under `$XDG_DATA_HOME`; set `GLOMPH_SCORES` to use another file).

## Maze files

Maze files are read by the same rules as MyMan's C engine: per-level
start positions, multi-line headers, colours, zap (teleport) cells, the
header's ghost count, and edges that wrap wherever both sides are open.
The test suite checks that every dot in every shipped level can be
reached. Six levels are sealed off in the maze files themselves and are
listed in `tests/test_maze.py`.

The shipped mazes are bundled into the installed package. To play mazes
from somewhere else, point `GLOMPH_ASSETS` at a directory containing a
`mazes/` subdirectory, or pass a maze file path directly.

## Development

```bash
pip install -e ".[dev]"
pytest -q
ruff check glomph tests
mypy glomph
```

## Credits

Based on MyMan by Benjamin C. Wiley Sittler (1997-2009). Code is under
the MIT licence (see `LICENSE` at the repository root, bundled into the
package); maze data is public domain (CC0). Pac-Man is a trademark of
Bandai Namco Entertainment; this game is unofficial. Run
`glomph --credits` for the full text.
