import json

import pytest

from app import db, events
from tests.conftest import FRENCH, make_pdf


def upload(client, content, name="Cours SOA.pdf", **data):
    return client.post("/documents", files={"file": (name, content, "application/pdf")}, data=data)


def outbox():
    with db.connect() as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM outbox ORDER BY id")]


def test_import_stores_document_extracts_and_event(client):
    content = make_pdf([FRENCH, FRENCH], [[1, "Un", 1], [1, "Deux", 2]])
    response = upload(client, content)
    assert response.status_code == 201
    document = response.json()
    assert (document["title"], document["language"], document["extract_count"]) == ("Cours SOA", "fr", 2)
    assert client.get("/documents").json() == [document]

    extracts = client.get(f"/documents/{document['id']}/extracts", params={"page": 2}).json()
    assert [(e["page"], e["chapter"]) for e in extracts] == [(2, "Deux")]
    assert client.get(f"/documents/{document['id']}/file").content == content

    [row] = outbox()
    event = json.loads(row["body"])
    assert event["event_type"] == "DocumentImported" and row["sent_at"] is None
    assert event["data"]["document_id"] == document["id"]
    assert event["data"]["language"] == "fr"
    assert event["data"]["extracts"][1] == {
        "extract_id": extracts[0]["id"], "page": 2, "chapter": "Deux", "text": extracts[0]["text"],
    }


def test_same_pdf_is_refused_the_second_time(client):
    content = make_pdf([FRENCH])
    upload(client, content)
    assert upload(client, content, name="copie.pdf").status_code == 409
    assert len(outbox()) == 1


def test_bad_file_leaves_nothing_behind(client):
    assert upload(client, b"bonjour").status_code == 422
    assert client.get("/documents").json() == [] and outbox() == []


def test_unknown_document(client):
    for path in ("/documents/9", "/documents/9/extracts", "/documents/9/file"):
        assert client.get(path).status_code == 404


def test_event_stays_in_outbox_when_rabbitmq_is_down(client, monkeypatch):
    upload(client, make_pdf([FRENCH]))

    def refuse(*args):
        raise ConnectionError

    monkeypatch.setattr(events.pika, "BlockingConnection", refuse)
    with pytest.raises(ConnectionError):
        events.publish_pending()
    assert outbox()[0]["sent_at"] is None


def test_swagger_uses_the_gateway_prefix(client):
    assert "/api/document/openapi.json" in client.get("/docs").text
    assert client.get("/openapi.json").json()["servers"] == [{"url": "/api/document"}]
