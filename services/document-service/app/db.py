"""Base SQLite du Document Service. Aucun autre service n'y accède."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    filename    TEXT NOT NULL,
    sha256      TEXT NOT NULL UNIQUE,   -- empreinte du fichier, contre les doublons
    language    TEXT NOT NULL,          -- fr, en, ar...
    page_count  INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS extracts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id),
    page        INTEGER NOT NULL,
    chapter     TEXT NOT NULL,
    text        TEXT NOT NULL
);
-- Événements à envoyer à RabbitMQ (voir events.py)
CREATE TABLE IF NOT EXISTS outbox (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type  TEXT NOT NULL,
    body        TEXT NOT NULL,
    sent_at     TEXT                    -- vide tant que RabbitMQ n'a pas confirmé
);
"""


@contextmanager
def connect():
    """Ouvre une transaction : tout est enregistré, ou rien en cas d'erreur."""
    connection = sqlite3.connect(DATA_DIR / "documents.db", timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db():
    (DATA_DIR / "files").mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript(SCHEMA)
