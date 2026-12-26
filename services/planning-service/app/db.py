"""Base SQLite du Planning Service. Aucun autre service n'y accède."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))

SCHEMA = """
-- Une carte par question déjà répondue (méthode de Leitner)
CREATE TABLE IF NOT EXISTS cards (
    question_id    INTEGER PRIMARY KEY,     -- identifiant donné par le Quiz Service
    document_id    INTEGER NOT NULL,
    document_title TEXT NOT NULL,
    chapter        TEXT NOT NULL,
    page           INTEGER NOT NULL,
    box            INTEGER NOT NULL CHECK (box BETWEEN 1 AND 5),
    due_date       TEXT NOT NULL,           -- prochaine révision, AAAA-MM-JJ
    last_correct   INTEGER NOT NULL,        -- résultat de la dernière réponse
    answer_count   INTEGER NOT NULL
);
-- Événements déjà traités, pour ignorer les doublons
CREATE TABLE IF NOT EXISTS processed_events (
    event_id TEXT PRIMARY KEY
);
"""


@contextmanager
def connect():
    """Ouvre une transaction : tout est enregistré, ou rien en cas d'erreur."""
    connection = sqlite3.connect(DATA_DIR / "planning.db", timeout=10)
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
