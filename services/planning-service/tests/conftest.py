import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db, events, main

TODAY = date(2026, 12, 26)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Service avec une base vide, sans RabbitMQ, le 26 décembre 2026."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "start_consumer", lambda queue, handler: None)
    monkeypatch.setattr(main, "today", lambda: TODAY)
    monkeypatch.setattr(main, "LOAD_DEMO", False)
    with TestClient(main.app, root_path="/api/planning") as test_client:
        yield test_client


def quiz_completed(event_id, results, at="2026-12-26T10:00:00+00:00", chapter="A", document_id=3):
    """Simule QuizCompleted. results = {question_id: réussite}, page = 10 + question_id."""
    events.handle_message(json.dumps({
        "event_id": event_id, "event_type": "QuizCompleted", "occurred_at": at,
        "data": {"quiz_id": 1, "answers": [
            {"question_id": i, "document_id": document_id, "document_title": "Cours SOA",
             "chapter": chapter, "page": 10 + i, "correct": correct} for i, correct in results.items()
        ]},
    }).encode(), main.update_cards)
