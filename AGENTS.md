# Glomph Maze - Agent Guidelines

Glomph Maze is a Python curses game rewritten from MyMan (C, 1997-2009).
The C engine has been removed; if you need to check how MyMan behaved,
read it in git history (before the "Remove the C version" commit) or at
<https://github.com/kragen/myman>. Do not reintroduce C code.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q                 # tests
ruff check glomph tests   # lint
mypy glomph               # strict type check
glomph                    # play; glomph --demo to watch the autopilot
```

## Conventions

- Work on `main`; commit and push directly.
- Keep game logic out of `renderer.py` and testable without a terminal.
- Mark which rules are faithful to MyMan and which are ours.
- Credit MyMan and Benjamin C. Wiley Sittler; keep the trademark note
  (Pac-Man is Bandai Namco's; the game is unofficial).
- Cutscenes and new content must be original, not copies of Namco's.

See CONTRIBUTING.md for the code layout.
