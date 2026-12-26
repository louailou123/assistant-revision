import json
import threading

import pytest
from fastapi.testclient import TestClient

from app import db, main


def raw_question(question, correct="Un contrat de service", wrong=None):
    wrong = wrong or ["Une base de données partagée", "Un fichier de configuration", "Une page web"]
    return {"question": question, "correct_answer": correct, "wrong_answers": wrong}


GOOD = json.dumps({"questions": [
    raw_question("Quel élément décrit les opérations proposées par un service ?"),
    raw_question("Pourquoi chaque service possède-t-il sa propre base de données ?",
                 "Pour rester indépendant des autres services",
                 ["Pour ralentir les échanges", "Pour partager toutes les tables", "Pour éviter les sauvegardes"]),
]}, ensure_ascii=False)


@pytest.fixture
def answers(monkeypatch):
    """Faux Ollama : renvoie les réponses de cette liste, dans l'ordre."""
    from app import ollama
    queue = []

    def fake_generate(prompt, schema, temperature):
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(ollama, "generate", fake_generate)
    return queue


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Service avec une base vide, sans RabbitMQ, sans Ollama ni worker."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "start_publisher", threading.Event)
    monkeypatch.setattr(main, "start_worker", threading.Event)
    monkeypatch.setattr(main, "start_consumer", lambda queue, handler: None)
    with TestClient(main.app, root_path="/api/llm") as test_client:
        yield test_client
