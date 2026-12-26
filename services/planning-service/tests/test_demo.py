from pathlib import Path

import pytest

from app import main

DATA = Path(__file__).parents[3] / "data"


@pytest.fixture(autouse=True)
def demo_on(client, monkeypatch):
    monkeypatch.setattr(main, "LOAD_DEMO", True)


def test_demo_history(client, monkeypatch):
    monkeypatch.setattr(main, "DEMO_DIR", DATA)
    monkeypatch.setattr(main, "today", lambda: main.datetime.now(main.TIMEZONE).date())
    main.load_demo()
    main.load_demo()
    assert client.get("/due").json()["question_ids"] == [9, 10, 11, 7, 3, 4]
    [weak] = client.get("/weak-points").json()
    assert (weak["chapter"], weak["success_rate"]) == ("3. Communication asynchrone", 25)
    assert sorted(card["box"] for card in client.get("/cards").json()) == [1] * 3 + [2] * 3 + [3] * 4 + [4] * 2
