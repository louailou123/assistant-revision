"""Base SQLite du LLM Service. Aucun autre service n'y accède."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))

SCHEMA = """
-- Une tâche par document importé
CREATE TABLE IF NOT EXISTS jobs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id    INTEGER NOT NULL,
    document_title TEXT NOT NULL,
    language       TEXT NOT NULL,
    created_at     TEXT NOT NULL
);
-- Les extraits à traiter : c'est aussi la file d'attente du worker
CREATE TABLE IF NOT EXISTS job_extracts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id         INTEGER NOT NULL REFERENCES jobs(id),
    extract_id     INTEGER NOT NULL,
    page           INTEGER NOT NULL,
    chapter        TEXT NOT NULL,
    text           TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'pending',  -- pending, running, done, failed
    attempts       INTEGER NOT NULL DEFAULT 0,
    question_count INTEGER NOT NULL DEFAULT 0,
    seconds        REAL NOT NULL DEFAULT 0,
    model          TEXT,
    error          TEXT
);
-- Événements déjà traités, pour ignorer les doublons
CREATE TABLE IF NOT EXISTS processed_events (
    event_id TEXT PRIMARY KEY
);
-- Événements à envoyer à RabbitMQ (voir events.py)
CREATE TABLE IF NOT EXISTS outbox (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type  TEXT NOT NULL,
    body        TEXT NOT NULL,
    sent_at     TEXT
);
"""


@contextmanager
def connect():
    """Ouvre une transaction : tout est enregistré, ou rien en cas d'erreur."""
    connection = sqlite3.connect(DATA_DIR / "llm.db", timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript(SCHEMA)
