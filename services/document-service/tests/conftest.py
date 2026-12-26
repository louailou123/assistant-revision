import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import db, events, main

FRENCH = "Une architecture orientée services découpe une application en services indépendants. " * 3
ENGLISH = "A service oriented architecture splits an application into small independent services. " * 3


def make_pdf(pages, toc=None, **save_options):
    pdf = pymupdf.open()
    for text in pages:
        pdf.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 750), text)
    if toc:
        pdf.set_toc(toc)
    return pdf.tobytes(**save_options)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Service avec une base vide et sans connexion à RabbitMQ."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "start_publisher", lambda: events.threading.Event())
    monkeypatch.setattr(main, "LOAD_DEMO", False)
    with TestClient(main.app, root_path="/api/document") as test_client:
        yield test_client


def outbox():
    with db.connect() as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM outbox ORDER BY id")]
