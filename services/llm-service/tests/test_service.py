import json

import pytest

from app import db, events, ollama, worker
from tests.conftest import GOOD


def import_event(pages=2, event_id="evt-1"):
    return json.dumps({"event_id": event_id, "event_type": "DocumentImported", "data": {
        "document_id": 3, "title": "Cours SOA", "language": "fr",
        "extracts": [{"extract_id": 100 + p, "page": p, "chapter": "Intro", "text": f"texte {p}"}
                     for p in range(1, pages + 1)],
    }}).encode()


def receive(**options):
    events.handle_message(import_event(**options), worker.create_job)


def run_worker():
    while extract := worker.next_extract():
        worker.process(extract)


def outbox():
    with db.connect() as connection:
        return [json.loads(row["body"]) for row in connection.execute("SELECT body FROM outbox ORDER BY id")]


def test_full_generation(client, answers):
    receive()
    assert client.get("/jobs").json()[0]["status"] == "pending"
    answers += [GOOD, GOOD]
    run_worker()

    job = client.get("/jobs/1").json()
    assert (job["status"], job["done"], job["total"], job["question_count"]) == ("done", 2, 2, 4)
    first = outbox()[0]
    assert first["event_type"] == "QuestionsGenerated"
    data = first["data"]
    assert (data["document_id"], data["extract_id"], data["page"], data["chapter"]) == (3, 101, 1, "Intro")
    assert set(data["questions"][0]) == {"question", "choices", "correct_index"}


def test_api_never_shows_questions_or_answers(client, answers):
    receive()
    answers += [GOOD, GOOD]
    run_worker()
    for path in ("/jobs", "/jobs/1", "/stats"):
        text = client.get(path).text
        assert "contrat de service" not in text and "correct" not in text


def test_same_event_twice_creates_one_job(client):
    receive()
    receive()
    assert len(client.get("/jobs").json()) == 1


def test_malformed_event_is_not_marked_as_processed(client):
    with pytest.raises(KeyError):
        events.handle_message(b'{"event_id": "x", "data": {}}', worker.create_job)
    with db.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM processed_events").fetchone()[0] == 0


def test_failed_extract_can_be_retried(client, answers):
    receive()
    answers += ["non", "non", "non", GOOD]
    run_worker()
    job = client.get("/jobs/1").json()
    assert (job["status"], job["failed"]) == ("partial", 1)
    assert "JSON invalide" in job["extracts"][0]["error"]

    client.post("/jobs/1/retry")
    answers.append(GOOD)
    run_worker()
    assert client.get("/jobs/1").json()["status"] == "done"
    assert client.post("/jobs/9/retry").status_code == 404


def test_work_resumes_when_ollama_comes_back(client, answers):
    receive(pages=1)
    answers.append(ollama.OllamaUnavailable("coupé"))
    with pytest.raises(ollama.OllamaUnavailable):
        run_worker()
    worker.reset_running()
    answers.append(GOOD)
    run_worker()
    assert client.get("/jobs/1").json()["status"] == "done"


def test_long_documents_are_sampled_evenly():
    pages = [extract["page"] for extract in worker.select_extracts([{"page": p} for p in range(1, 41)])]
    assert pages == [1, 5, 9, 13, 17, 21, 25, 29, 33, 37]


def test_stats(client, answers, monkeypatch):
    monkeypatch.setattr(ollama, "loaded_memory_mb", lambda: 2300)
    assert client.get("/stats").json()["seconds_per_question"] is None
    receive(pages=1)
    answers.append(GOOD)
    run_worker()
    stats = client.get("/stats").json()
    assert stats["question_count"] == 2 and stats["model_memory_mb"] == 2300
