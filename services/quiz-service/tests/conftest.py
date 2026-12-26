import json
import threading

import pytest
from fastapi.testclient import TestClient

from app import db, events, main


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Service avec une base vide et sans RabbitMQ."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "start_publisher", threading.Event)
    monkeypatch.setattr(main, "start_consumer", lambda queue, handler: None)
    monkeypatch.setattr(main, "LOAD_DEMO", False)
    with TestClient(main.app, root_path="/api/quiz") as test_client:
        yield test_client


def receive(event_id="evt-1", document_id=3, page=14, chapter="Les services", count=2, **changes):
    """Simule l'événement QuestionsGenerated. La bonne réponse est toujours « juste » (index 2)."""
    questions = [{"question": f"Question {i} page {page} ?", "choices": ["a", "b", "juste", "d"],
                  "correct_index": 2} | changes for i in range(count)]
    events.handle_message(json.dumps({"event_id": event_id, "event_type": "QuestionsGenerated", "data": {
        "document_id": document_id, "document_title": "Cours SOA", "language": "fr", "extract_id": 1,
        "page": page, "chapter": chapter, "questions": questions,
    }}).encode(), main.store_questions)


def outbox():
    with db.connect() as connection:
        return [json.loads(row["body"]) for row in connection.execute("SELECT body FROM outbox ORDER BY id")]
