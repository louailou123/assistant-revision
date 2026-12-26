from datetime import date

import pytest

from app.leitner import next_review

TODAY = date(2026, 12, 26)


@pytest.mark.parametrize("box, new_box, new_due", [
    (1, 2, date(2026, 12, 28)),
    (2, 3, date(2026, 12, 30)),
    (3, 4, date(2027, 1, 2)),
    (4, 5, date(2027, 1, 10)),
    (5, 5, date(2027, 1, 10)),
])
def test_correct_answer_moves_up(box, new_box, new_due):
    assert next_review(box, TODAY, True, TODAY) == (new_box, new_due)


@pytest.mark.parametrize("box", [1, 3, 5])
def test_wrong_answer_returns_to_box_one(box):
    assert next_review(box, date(2027, 1, 5), False, TODAY) == (1, date(2026, 12, 27))


def test_early_correct_answer_changes_nothing():
    due = date(2026, 12, 27)
    assert next_review(2, due, True, TODAY) == (2, due)


def test_late_correct_answer_counts_from_today():
    assert next_review(1, date(2026, 12, 1), True, TODAY) == (2, date(2026, 12, 28))
