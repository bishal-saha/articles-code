"""Output formatting; needs no database."""

from tuning.bench import Result, line


def test_a_measurement_prints_recall_and_rows() -> None:
    assert line("hnsw ef_search=40", Result(1.0, 10.0)).endswith("recall@10 1.000   rows 10.00")


def test_a_planner_flag_prints_yes_or_no_not_a_recall() -> None:
    assert line("  ...planner used the ivfflat index", True).endswith(" yes")
    assert line("  ...planner used the ivfflat index", False).endswith(" no")
    assert "recall" not in line("flag", True)
