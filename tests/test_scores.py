"""Saved high scores."""

from pathlib import Path

from glomph.scores import TABLE_SIZE, best_score, high_scores, record_score


def test_scores_are_kept_per_maze_best_first(tmp_path: Path) -> None:
    path = tmp_path / "scores.json"
    assert record_score("pac", 500, 2, path) == 1
    assert record_score("pac", 900, 3, path) == 1
    assert record_score("pac", 700, 2, path) == 2
    assert record_score("other", 50, 1, path) == 1
    assert [s.score for s in high_scores("pac", path)] == [900, 700, 500]
    assert best_score("other", path) == 50
    assert best_score("missing", path) == 0


def test_table_keeps_only_the_best_ten(tmp_path: Path) -> None:
    path = tmp_path / "scores.json"
    for score in range(100, 100 * (TABLE_SIZE + 1), 100):
        record_score("m", score, 1, path)
    assert record_score("m", 50, 1, path) is None
    assert record_score("m", 100, 1, path) is None  # a tie ranks below the score already there
    assert len(high_scores("m", path)) == TABLE_SIZE


def test_zero_score_is_not_recorded(tmp_path: Path) -> None:
    assert record_score("m", 0, 1, tmp_path / "s.json") is None


def test_damaged_file_reads_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "scores.json"
    path.write_text("{not json", encoding="utf-8")
    assert high_scores("m", path) == []
    assert record_score("m", 10, 1, path) == 1
