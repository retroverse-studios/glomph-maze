"""High-score table, saved between games.

Scores are kept per maze file, best ten each, in a JSON file under the
user's data directory ($XDG_DATA_HOME/glomph, or ~/.local/share/glomph).
`GLOMPH_SCORES` overrides the file path. A missing or damaged file just
means an empty table: high scores must never stop the game.
"""

from __future__ import annotations

import contextlib
import json
import os
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

TABLE_SIZE = 10


@dataclass(frozen=True)
class Score:
    score: int
    level: int
    day: str  # ISO date the game was played


def scores_path() -> Path:
    override = os.environ.get("GLOMPH_SCORES")
    if override:
        return Path(override)
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "glomph" / "scores.json"


def _read(path: Path) -> dict[str, list[Score]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    table: dict[str, list[Score]] = {}
    if not isinstance(raw, dict):
        return table
    for maze, entries in raw.items():
        if not isinstance(entries, list):
            continue
        good = []
        for e in entries:
            with contextlib.suppress(KeyError, TypeError, ValueError):
                good.append(Score(int(e["score"]), int(e["level"]), str(e["day"])))
        table[str(maze)] = sorted(good, key=lambda s: -s.score)[:TABLE_SIZE]
    return table


def high_scores(maze: str, path: Path | None = None) -> list[Score]:
    """The saved table for one maze, best first."""
    return _read(path or scores_path()).get(maze, [])


def best_score(maze: str, path: Path | None = None) -> int:
    table = high_scores(maze, path)
    return table[0].score if table else 0


def record_score(maze: str, score: int, level: int, path: Path | None = None) -> int | None:
    """Add a finished game. Returns its 1-based place in the table, or None
    if it did not make the table (or the score is 0).
    """
    if score <= 0:
        return None
    path = path or scores_path()
    table = _read(path)
    existing = table.get(maze, [])
    # A new score ranks below any equal score already in the table.
    place = sum(1 for s in existing if s.score >= score) + 1
    if place > TABLE_SIZE:
        return None
    entry = Score(score, level, date.today().isoformat())
    table[maze] = [*existing[: place - 1], entry, *existing[place - 1 :]][:TABLE_SIZE]
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({k: [asdict(s) for s in v] for k, v in table.items()}, indent=1), encoding="utf-8")
        tmp.replace(path)
    return place
