"""Travail en arrière-plan : une seule génération à la fois.

La table job_extracts sert de file d'attente. Si le service redémarre,
le travail reprend là où il s'était arrêté.
"""
import logging
import os
import threading
import time

from app import generator, ollama
from app.db import connect
from app.events import now, save_event

MAX_EXTRACTS = int(os.getenv("MAX_EXTRACTS") or 10)
log = logging.getLogger("uvicorn.error")


def select_extracts(extracts: list[dict]) -> list[dict]:
    """Garde au plus MAX_EXTRACTS extraits, répartis dans tout le cours."""
    if len(extracts) <= MAX_EXTRACTS:
        return extracts
    return [extracts[i * len(extracts) // MAX_EXTRACTS] for i in range(MAX_EXTRACTS)]


def create_job(db, data: dict):
    """Réception de DocumentImported : on note le travail à faire."""
    job_id = db.execute(
        "INSERT INTO jobs (document_id, document_title, language, created_at) VALUES (?, ?, ?, ?)",
        (data["document_id"], data["title"], data["language"], now()),
    ).lastrowid
    for extract in select_extracts(data["extracts"]):
        db.execute(
            "INSERT INTO job_extracts (job_id, extract_id, page, chapter, text) VALUES (?, ?, ?, ?, ?)",
            (job_id, extract["extract_id"], extract["page"], extract["chapter"], extract["text"]),
        )


def next_extract() -> dict | None:
    with connect() as db:
        row = db.execute("""
            SELECT e.*, j.document_id, j.document_title, j.language
            FROM job_extracts e JOIN jobs j ON j.id = e.job_id
            WHERE e.status = 'pending' ORDER BY e.id LIMIT 1
        """).fetchone()
        if row:
            db.execute("UPDATE job_extracts SET status = 'running' WHERE id = ?", (row["id"],))
    return dict(row) if row else None


def process(extract: dict):
    start = time.monotonic()
    try:
        questions, attempts = generator.generate_questions(
            extract["text"], extract["chapter"], extract["language"]
        )
        status, error = "done", None
    except generator.InvalidAnswer as failure:
        questions, attempts = [], generator.MAX_ATTEMPTS
        status, error = "failed", str(failure)
    seconds = round(time.monotonic() - start, 1)

    # Le résultat et l'événement sont enregistrés ensemble.
    with connect() as db:
        db.execute(
            "UPDATE job_extracts SET status = ?, attempts = ?, question_count = ?,"
            " seconds = ?, model = ?, error = ? WHERE id = ?",
            (status, attempts, len(questions), seconds, ollama.MODEL, error, extract["id"]),
        )
        if questions:
            save_event(db, "QuestionsGenerated", {
                "document_id": extract["document_id"],
                "document_title": extract["document_title"],
                "language": extract["language"],
                "extract_id": extract["extract_id"],
                "page": extract["page"],
                "chapter": extract["chapter"],
                "questions": questions,
            })
    log.info("Page %d : %s en %.0f s (%d essai(s))", extract["page"], status, seconds, attempts)


def reset_running():
    """Un extrait resté « running » a été interrompu : il faut le refaire."""
    with connect() as db:
        db.execute("UPDATE job_extracts SET status = 'pending' WHERE status = 'running'")


def start_worker() -> threading.Event:
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                reset_running()
                ollama.ensure_model()
                while not stop.is_set():
                    extract = next_extract()
                    if extract:
                        process(extract)
                    else:
                        stop.wait(2)
            except ollama.OllamaUnavailable as error:
                log.warning("Ollama indisponible, nouvel essai dans 10 s (%s)", error)
            except Exception:
                log.exception("Erreur du worker, nouvel essai dans 10 s")
            stop.wait(10)

    threading.Thread(target=loop, daemon=True).start()
    return stop
