import sqlite3

import pytest

from tests.conftest import quiz_completed


def cards(client):
    return {card["question_id"]: (card["box"], card["due_date"]) for card in client.get("/cards").json()}


def test_first_answers_create_cards(client):
    quiz_completed("e1", {1: True, 2: False})
    assert cards(client) == {1: (2, "2026-12-28"), 2: (1, "2026-12-27")}


def test_due_lists_urgent_questions_first(client):
    assert client.get("/due").json() == {"day": "2026-12-26", "total": 0, "question_ids": []}
    quiz_completed("e1", {1: True, 2: False, 3: False})
    assert client.get("/due").json()["question_ids"] == []
    assert client.get("/due", params={"day": "2026-12-27"}).json()["question_ids"] == [2, 3]
    later = client.get("/due", params={"day": "2026-12-28", "limit": 2}).json()
    assert (later["total"], later["question_ids"]) == (3, [2, 3])


def test_review_moves_the_card(client):
    quiz_completed("e1", {1: False}, at="2026-12-25T10:00:00+00:00")
    assert client.get("/due").json()["question_ids"] == [1]
    quiz_completed("e2", {1: True})
    assert cards(client) == {1: (2, "2026-12-28")}
    assert client.get("/due").json()["question_ids"] == []
    assert client.get("/cards").json()[0]["answer_count"] == 2


def test_same_event_twice_counts_once(client):
    quiz_completed("e1", {1: False}, at="2026-12-24T10:00:00+00:00")
    quiz_completed("e2", {1: True})
    quiz_completed("e2", {1: True})
    assert client.get("/cards").json()[0]["answer_count"] == 2


def test_quiz_date_is_used_even_if_received_later(client):
    quiz_completed("e1", {1: False}, at="2026-12-20T10:00:00+00:00")
    assert cards(client) == {1: (1, "2026-12-21")}


def test_date_uses_local_time(client):
    quiz_completed("e1", {1: False}, at="2026-12-25T23:30:00+00:00")  # déjà le 26 à Alger
    assert cards(client) == {1: (1, "2026-12-27")}


def test_weak_points(client):
    quiz_completed("e1", {1: True, 2: False, 3: False}, chapter="A")
    quiz_completed("e2", {4: True, 5: True, 6: True, 7: False, 8: False}, chapter="B")
    progress = client.get("/progress").json()
    assert [(c["chapter"], c["success_rate"], c["is_weak"]) for c in progress] == [("A", 33, True), ("B", 60, False)]
    [weak] = client.get("/weak-points").json()
    assert weak["chapter"] == "A" and weak["pages_to_review"] == [12, 13] and weak["question_count"] == 3


def test_a_chapter_stops_being_weak_after_a_good_review(client):
    quiz_completed("e1", {1: False}, at="2026-12-25T10:00:00+00:00")
    quiz_completed("e2", {1: True})
    assert client.get("/weak-points").json() == []


def test_same_chapter_name_in_two_documents(client):
    quiz_completed("e1", {1: True}, chapter="Introduction", document_id=1)
    quiz_completed("e2", {2: False}, chapter="Introduction", document_id=2)
    assert [(c["document_id"], c["success_rate"]) for c in client.get("/progress").json()] == [(2, 0), (1, 100)]


def test_schedule_puts_late_reviews_today(client):
    quiz_completed("e1", {1: False}, at="2026-12-20T10:00:00+00:00", chapter="A")
    quiz_completed("e2", {2: False}, at="2026-12-25T10:00:00+00:00", chapter="A")
    quiz_completed("e3", {3: True}, chapter="B")
    schedule = client.get("/schedule").json()
    assert [(d["day"], d["total"], d["chapters"][0]["chapter"]) for d in schedule] == [
        ("2026-12-26", 2, "A"), ("2026-12-28", 1, "B")]


def test_bad_event_changes_nothing(client):
    with pytest.raises(sqlite3.IntegrityError):
        quiz_completed("e1", {1: True, 2: None})
    assert client.get("/cards").json() == []


def test_chapters_follow_the_course_order(client):
    quiz_completed("e10", {90: False}, chapter="10. Sauvegarde")
    quiz_completed("e2", {5: False}, chapter="2. Systèmes")
    expected = ["2. Systèmes", "10. Sauvegarde"]
    assert [chapter["chapter"] for chapter in client.get("/progress").json()] == expected
    assert [chapter["chapter"] for chapter in client.get("/schedule").json()[0]["chapters"]] == expected
