# Contributing to Glomph Maze

Glomph Maze is a terminal maze-chase game in Python. It needs Python
3.10 or later and the standard library's `curses`; there are no other
runtime dependencies.

## Set up

```bash
git clone git@github.com:michaelborck-dev/glomph-maze.git
cd glomph-maze
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Before committing

```bash
pytest -q
ruff check glomph tests tools web/play/py
mypy glomph
```

CI runs the same three checks, then lists the mazes from the installed
package.

## Layout

```
glomph/          the game
  maze.py        maze file loader (MyMan's rules)
  entities.py    hero and ghosts
  game.py        rules: levels, scoring, fright, fruit, ghost release
  autopilot.py   the demo-mode player
  cutscenes.py   between-level scenes, as pure frame functions
  renderer.py    curses drawing
  scores.py      saved high scores
  sound.py       synthesised sound or terminal beeps
  tiles.py       MyMan's tile and sprite files (large and huge sizes)
  __main__.py    command line, title screen and game loop
tests/           pytest suite
web/             website (GitHub Pages) and the browser version in web/play/
tools/           release helpers (build_pyz.py)
assets/mazes/    the 241 maze files (public domain, CC0)
assets/          MyMan's tiles, sprites, sounds and graphics (CC0)
```

## Style

- Type hints everywhere; `mypy --strict` must pass.
- Keep game rules free of curses so they can be tested without a
  terminal. Drawing belongs in `renderer.py`.
- Comments explain why, not what.
- Where a rule comes from MyMan, say so in a comment or docstring;
  where we chose our own, say that too.

## Mazes

Maze files are text; see any file in `assets/mazes/` and the "Maze
files" section of the README. The test suite checks that every dot in
every shipped level can be reached, so run `pytest` after adding one.

## Licence

By contributing, you agree that your contributions are licensed under
the project's MIT licence. See [LICENSE](LICENSE).
