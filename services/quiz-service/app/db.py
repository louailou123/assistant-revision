"""Base SQLite du Quiz Service. Aucun autre service n'y accède."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))

SCHEMA = """
-- Banque de questions
CREATE TABLE IF NOT EXISTS questions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id    INTEGER NOT NULL,
    document_title TEXT NOT NULL,
    page           INTEGER NOT NULL,       -- page source dans le PDF
    chapter        TEXT NOT NULL,
    question       TEXT NOT NULL,
    choices        TEXT NOT NULL,          -- liste JSON de 4 textes
    correct_index  INTEGER NOT NULL CHECK (correct_index BETWEEN 0 AND 3)
);
-- Sessions de quiz
CREATE TABLE IF NOT EXISTS quizzes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT NOT NULL,
    submitted_at TEXT,                     -- vide tant que le quiz n'est pas soumis
    score        INTEGER
);
-- Questions d'une session et réponses de l'étudiant
CREATE TABLE IF NOT EXISTS quiz_questions (
    quiz_id      INTEGER NOT NULL REFERENCES quizzes(id),
    question_id  INTEGER NOT NULL REFERENCES questions(id),
    position     INTEGER NOT NULL,
    chosen_index INTEGER,                  -- vide si l'étudiant n'a pas répondu
    is_correct   INTEGER,
    PRIMARY KEY (quiz_id, question_id)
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
    connection = sqlite3.connect(DATA_DIR / "quiz.db", timeout=10)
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
