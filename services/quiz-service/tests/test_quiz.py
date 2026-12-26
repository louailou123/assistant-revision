import sqlite3

import pytest

from tests.conftest import outbox, receive


def submit(client, quiz, *choices):
    answers = [{"question_id": q["id"], "choice_index": c}
               for q, c in zip(quiz["questions"], choices) if c is not None]
    return client.post(f"/quizzes/{quiz['id']}/submit", json={"answers": answers})


def test_correct_answer_is_hidden_until_submission(client):
    receive()
    created = client.post("/quizzes", json={"document_id": 3})
    quiz = created.json()
    assert created.status_code == 201 and quiz["total"] == 2
    for response in (created, client.get(f"/quizzes/{quiz['id']}"), client.get("/questions"), client.get("/quizzes")):
        assert "correct" not in response.text

    corrected = submit(client, quiz, 2, 0).json()
    assert corrected["score"] == 1
    first, second = corrected["questions"]
    assert (first["is_correct"], first["correct_index"], first["page"]) == (True, 2, 14)
    assert (second["is_correct"], second["chosen_index"], second["correct_index"]) == (False, 0, 2)
    assert client.get(f"/quizzes/{quiz['id']}").json() == corrected


def test_quiz_completed_event(client):
    receive()
    quiz = client.post("/quizzes", json={"document_id": 3}).json()
    submit(client, quiz, 2, 1)
    [event] = outbox()
    assert event["event_type"] == "QuizCompleted" and event["event_id"]
    ids = [q["id"] for q in quiz["questions"]]
    common = {"document_id": 3, "document_title": "Cours SOA", "chapter": "Les services", "page": 14}
    assert event["data"] == {"quiz_id": quiz["id"], "answers": [
        {"question_id": ids[0], "correct": True} | common,
        {"question_id": ids[1], "correct": False} | common,
    ]}


def test_second_submission_is_refused(client):
    receive()
    quiz = client.post("/quizzes", json={"document_id": 3}).json()
    submit(client, quiz, 0, 0)
    assert submit(client, quiz, 2, 2).status_code == 409
    assert client.get(f"/quizzes/{quiz['id']}").json()["score"] == 0
    assert len(outbox()) == 1


def test_unanswered_question_is_wrong(client):
    receive()
    quiz = client.post("/quizzes", json={"document_id": 3}).json()
    corrected = submit(client, quiz, 2, None).json()
    assert corrected["score"] == 1 and corrected["questions"][1]["chosen_index"] is None


def test_invalid_submissions_change_nothing(client):
    receive()
    quiz = client.post("/quizzes", json={"document_id": 3}).json()
    url, first = f"/quizzes/{quiz['id']}/submit", quiz["questions"][0]["id"]
    good = {"question_id": first, "choice_index": 2}
    for answers in ([{"question_id": 999, "choice_index": 0}], [good, good], [good | {"choice_index": 4}]):
        response = client.post(url, json={"answers": answers})
        assert response.status_code == 422 and "correct" not in response.text
    assert client.post("/quizzes/99/submit", json={"answers": []}).status_code == 404
    assert client.get(f"/quizzes/{quiz['id']}").json()["submitted_at"] is None and outbox() == []


def test_review_quiz_uses_the_given_questions(client):
    receive(count=5)
    quiz = client.post("/quizzes", json={"question_ids": [4, 2, 4, 999]}).json()
    assert [q["id"] for q in quiz["questions"]] == [4, 2]
    assert client.post("/quizzes", json={"question_ids": [999]}).status_code == 404


def test_quiz_can_target_one_chapter(client):
    receive("e1", chapter="A")
    receive("e2", chapter="B")
    receive("e3", chapter="A", document_id=8)
    quiz = client.post("/quizzes", json={"document_id": 3, "chapter": "A"}).json()
    assert [(q["document_id"], q["chapter"]) for q in quiz["questions"]] == [(3, "A")] * 2


def test_new_questions_come_first(client):
    receive(count=6)
    first = client.post("/quizzes", json={"document_id": 3, "count": 3}).json()
    submit(client, first, 0, 0, 0)
    second = client.post("/quizzes", json={"document_id": 3, "count": 3}).json()
    assert not {q["id"] for q in first["questions"]} & {q["id"] for q in second["questions"]}


@pytest.mark.parametrize("body", [
    {}, {"document_id": 3, "question_ids": [1]}, {"question_ids": []}, {"document_id": 3, "count": 0},
])
def test_ambiguous_quiz_requests(client, body):
    assert client.post("/quizzes", json=body).status_code == 422


def test_same_event_twice_adds_questions_once(client):
    receive()
    receive()
    assert len(client.get("/questions", params={"document_id": 3}).json()) == 2


@pytest.mark.parametrize("change, error", [
    ({"choices": ["a", "b"]}, ValueError), ({"correct_index": 7}, sqlite3.IntegrityError),
])
def test_bad_event_adds_nothing(client, change, error):
    with pytest.raises(error):
        receive(**change)
    assert client.get("/questions").json() == []
    receive()  # le même identifiant reste utilisable
    assert len(client.get("/questions").json()) == 2
