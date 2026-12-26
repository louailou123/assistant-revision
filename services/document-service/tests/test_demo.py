from pathlib import Path

import pytest

from app import main
from tests.conftest import outbox

DATA = Path(__file__).parents[3] / "data"


@pytest.fixture(autouse=True)
def demo_on(client, monkeypatch):
    monkeypatch.setattr(main, "LOAD_DEMO", True)


def test_demo_is_loaded_once_without_generation(client, monkeypatch):
    monkeypatch.setattr(main, "DEMO_DIR", DATA)
    main.load_demo()
    main.load_demo()
    [document] = client.get("/documents").json()
    assert (document["id"], document["title"], document["extract_count"]) == (1, "Introduction à la SOA", 8)
    assert outbox() == []
