# Glomph Maze

<!-- BADGES:START -->
[![python](https://img.shields.io/badge/-python-blue?style=flat-square)](https://github.com/topics/python) [![cli-game](https://img.shields.io/badge/-cli--game-blue?style=flat-square)](https://github.com/topics/cli-game) [![curses](https://img.shields.io/badge/-curses-blue?style=flat-square)](https://github.com/topics/curses) [![console-game](https://img.shields.io/badge/-console--game-blue?style=flat-square)](https://github.com/topics/console-game) [![cross-platform](https://img.shields.io/badge/-cross--platform-blue?style=flat-square)](https://github.com/topics/cross-platform) [![maze-game](https://img.shields.io/badge/-maze--game-blue?style=flat-square)](https://github.com/topics/maze-game) [![pacman](https://img.shields.io/badge/-pacman-blue?style=flat-square)](https://github.com/topics/pacman) [![retro-gaming](https://img.shields.io/badge/-retro--gaming-blue?style=flat-square)](https://github.com/topics/retro-gaming) [![terminal](https://img.shields.io/badge/-terminal-blue?style=flat-square)](https://github.com/topics/terminal)
<!-- BADGES:END -->

![Glomph Mascot](images/glomph-mascot.png)

A terminal maze-chase game in the style of Pac-Man. Eat every dot, dodge
the ghosts, and turn the tables with a power pellet. Glomph Maze is a
revived fork of [MyMan](https://sourceforge.net/projects/myman/), the
text-mode game Benjamin C. Wiley Sittler wrote between 1997 and 2009,
rewritten in Python. It plays all 241 of MyMan's maze files (over 1,100
levels).

## Play

**In your browser:** <https://glomph-maze.retroverse.studio/play/>
(the same Python game, running on Pyodide).

**In your terminal** (Python 3.10 or later):

```bash
pipx install glomph-maze     # or: uv tool install glomph-maze, or: pip install glomph-maze
glomph               # MyMan's default maze
glomph --list        # every maze, with what inspired it
glomph pac           # a maze by name, or a path to your own maze file
glomph --help        # all options
```

**One file, no install:** download `glomph.pyz` from the
[latest release](https://github.com/retroverse-studios/glomph-maze/releases/latest)
and run `python3 glomph.pyz`.

On Windows, pip installs `windows-curses` for you; use Windows Terminal.
For synthesised sound instead of terminal beeps, install
`"glomph-maze[sound]"`.

## Features

- 241 maze files from MyMan, read by the same rules as the original
  engine: per-level layouts, colours, teleport cells and tunnels.
- Endless play: mazes repeat once a file runs out, a little faster each
  level, with shorter fright time, as in MyMan.
- Four ghost personalities, scatter and chase waves, ghosts leaving the
  house one at a time, bonus fruit, extra lives and saved high scores.
- A title screen, a self-playing demo when idle, and original cutscenes
  between levels.
- Four sizes, from MyMan's own tile art down to one column per cell,
  with scrolling for big mazes; colour or monochrome; terminal-beep or
  synthesised sound.

## Options

| Option | Effect |
|---|---|
| `maze` | maze name or path to a maze file (default: `maze`) |
| `--speed slow\|normal\|fast` | starting speed; `+`/`-` adjust it in game |
| `--lives N` | lives to start with (default 3) |
| `--ghosts N` | number of ghosts, 1-16 (default: the maze's own) |
| `--size auto\|large\|huge\|small\|tiny` | cell size (see below); auto picks large if the whole maze fits, else small |
| `--no-color`, `--no-sound` | play in monochrome or silently |
| `--demo` | start with the self-playing demo |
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

## Sizes

- **large**: MyMan's own bitmap tiles and sprites, four columns by two
  rows per cell. The default maze needs a 112x65 terminal to fit whole.
- **huge**: MyMan's ASCII-art set, five columns by three rows per cell.
- **small**: two columns per cell, which fits an 80x40 terminal.
- **tiny**: one column per cell.

Large and huge scroll to follow the hero when the maze is bigger than
the terminal. Z cycles the sizes in game.

## How a game runs

The game opens on a title screen; any key starts a game, and after 10
idle seconds the game plays itself as a demo (any key takes over). When
a game ends you are back at the title.

Each level ends when every dot and power pellet is eaten. Multi-level
maze files play level after level, and when a file runs out its mazes
repeat (from the header's `FLIP_TO` maze), so a game only ends when the
lives do. Following MyMan, each level runs 0.6% faster than the last,
and frightened time starts at 7 seconds and drops by a second a level,
to a floor of 2 seconds (our own; MyMan's reaches zero at level 8).
Bonus fruit appears twice a level, worth 100 to 5000 points.

The first ghost starts outside the house; the others leave one at a
time, two seconds apart, at the start of each level and after each
death. After levels 2, 5, 9, 13 and every fourth level on, a short
cutscene plays: Glomph Maze's own gags ("Boo!", "Conga", "Dot Thief"),
shown in turn where MyMan had its intermissions. Any key skips one.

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
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
ruff check glomph tests tools web/play/py
mypy glomph
```

The website and browser version live in `web/`. `web/play/` loads the
game's wheel into [Pyodide](https://pyodide.org) and swaps in small
stand-ins for `curses` and `simpleaudio` (`web/play/py/`) that draw on
a canvas and play sound with Web Audio. The game's screens are Python
generators that return how long to wait before the next frame, so the
browser runs them from a timer while the terminal sleeps. The Pages
workflow builds the wheel and publishes `web/` on every push to `main`.
To try it locally:

```bash
python -m build --wheel && cp dist/*.whl web/play/
printf '{"wheel": "%s", "version": "dev"}' "$(basename dist/*.whl)" > web/play/build.json
python -m http.server -d web 8000   # then open http://localhost:8000/play/
```

Releases: `python -m build && python tools/build_pyz.py` makes the
wheel, the source archive and `dist/glomph.pyz`; upload the first two
to PyPI with twine and attach all three to a GitHub release.

The itch.io page: `python tools/itch.py`, after a release build, makes
the zip to upload, the cover and the screenshots in `build/itch`. The
page in the zip is `itch/index.html`, with the website's own player.

## History

- **1998**: MyMan by Benjamin C. Wiley Sittler, a public-domain ncurses
  game.
- **1998-2009**: ports (DOS, VMS, Cygwin, SDL, GTK and more), tile sizes,
  game variants and the large maze collection. Version 0.4 (2003) moved
  the code from the public domain to a permissive licence; the maze,
  tile and sprite data stayed public domain. Last release: 0.7.0.
- **2025**: forked as Glomph Maze and modernised.
- **2026**: rewritten in Python. The C engine was kept as a reference
  while the rewrite caught up, then removed; it remains in the git
  history and in MyMan's own sources linked below.

## Who made this, and how

Benjamin C. Wiley Sittler wrote MyMan, and its mazes and tiles are the ones you play. Michael Borck directs the work on Glomph Maze, and reviews and approves what is released. Generative AI models wrote most of the Python, the tests and the text. [AI-USE.md](AI-USE.md) has the full account.

## Credits and licence

Code is under the MIT licence, the same terms as MyMan's (its README
calls them "BSD-style"; the text is the MIT licence). See
[LICENSE](LICENSE). Copyright 1997-2009 Benjamin C. Wiley Sittler for
MyMan; copyright 2025 Michael Borck for Glomph Maze.

Mazes, tiles, sprites and sounds were placed in the public domain by
MyMan's authors and are dedicated under CC0 here; see
[assets/LICENSE](assets/LICENSE). Each maze's `ABOUT` line names the
game that inspired it.

Original sources:
- Author's homepage: <https://xent.com/~bsittler/geocities/#myman>
- SourceForge project: <https://sourceforge.net/projects/myman/>
- Git mirror of the CVS history: <https://github.com/kragen/myman>

Pac-Man is a trademark of Bandai Namco Entertainment. Glomph Maze, like
MyMan, is unofficial and not affiliated with or endorsed by Bandai Namco.
`glomph --credits` prints this information from the game itself.
