from pathlib import Path

import pytest

from app import main

DATA = Path(__file__).parents[3] / "data"


@pytest.fixture(autouse=True)
def demo_on(client, monkeypatch):
    monkeypatch.setattr(main, "LOAD_DEMO", True)


def test_demo_questions(client, monkeypatch):
    monkeypatch.setattr(main, "DEMO_DIR", DATA)
    main.load_demo()
    main.load_demo()
    questions = client.get("/questions").json()
    assert [q["id"] for q in questions] == list(range(1, 17))
    assert all(len(set(q["choices"])) == 4 for q in questions)
