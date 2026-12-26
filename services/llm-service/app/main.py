"""LLM Service : génère les QCM avec Ollama, en arrière-plan.

Aucune route ne renvoie les questions ni les bonnes réponses : elles partent
seulement dans l'événement QuestionsGenerated.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app import ollama
from app.db import connect, init_db
from app.events import start_consumer, start_publisher
from app.worker import create_job, start_worker


class Job(BaseModel):
    id: int
    document_id: int
    document_title: str
    language: str
    created_at: str
    status: str  # pending, running, done, partial (des extraits ont échoué), failed
    total: int
    done: int
    failed: int
    question_count: int


class JobExtract(BaseModel):
    extract_id: int
    page: int
    chapter: str
    status: str
    attempts: int
    question_count: int
    seconds: float
    model: str | None
    error: str | None


class JobDetail(Job):
    extracts: list[JobExtract]


class ModelState(BaseModel):
    model: str
    status: str  # waiting, downloading, loading, ready, unavailable
    progress: int


class Stats(BaseModel):
    model: str
    question_count: int
    seconds_per_question: float | None
    average_attempts: float | None
    model_memory_mb: int | None


@asynccontextmanager
async def lifespan(app):
    init_db()
    stop_publisher = start_publisher()
    start_consumer("llm.document-imported", create_job)
    stop_worker = start_worker()
    yield
    stop_publisher.set()
    stop_worker.set()


app = FastAPI(
    title="LLM Service",
    description="Seul service qui parle à Ollama. Génère des QCM à partir des extraits de cours.",
    lifespan=lifespan,
)

SELECT_JOBS = """
    SELECT j.*, COUNT(e.id) AS total,
           COALESCE(SUM(e.status = 'done'), 0) AS done,
           COALESCE(SUM(e.status = 'failed'), 0) AS failed,
           COALESCE(SUM(e.status = 'running'), 0) AS running,
           COALESCE(SUM(e.question_count), 0) AS question_count
    FROM jobs j LEFT JOIN job_extracts e ON e.job_id = j.id
"""


def with_status(row) -> dict:
    job = dict(row)
    finished = job["done"] + job["failed"]
    if finished < job["total"]:
        job["status"] = "running" if finished or job["running"] else "pending"
    elif job["failed"] == 0:
        job["status"] = "done"
    else:
        job["status"] = "partial" if job["done"] else "failed"
    return job


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/model", response_model=ModelState)
def get_model():
    """État du modèle, avec le pourcentage de téléchargement au premier lancement."""
    return ollama.model_state


@app.get("/jobs", response_model=list[Job])
def list_jobs():
    with connect() as db:
        return [with_status(row) for row in db.execute(SELECT_JOBS + " GROUP BY j.id ORDER BY j.id DESC")]


@app.get("/jobs/{job_id}", response_model=JobDetail)
def get_job(job_id: int):
    with connect() as db:
        job = db.execute(SELECT_JOBS + " WHERE j.id = ? GROUP BY j.id", (job_id,)).fetchone()
        if job is None:
            raise HTTPException(404, "Tâche introuvable.")
        extracts = db.execute("SELECT * FROM job_extracts WHERE job_id = ? ORDER BY id", (job_id,))
        return with_status(job) | {"extracts": [dict(row) for row in extracts]}


@app.post("/jobs/{job_id}/retry", response_model=JobDetail)
def retry_job(job_id: int):
    """Relance les extraits en échec."""
    with connect() as db:
        db.execute(
            "UPDATE job_extracts SET status = 'pending', error = NULL WHERE job_id = ? AND status = 'failed'",
            (job_id,),
        )
    return get_job(job_id)


@app.get("/stats", response_model=Stats)
def get_stats():
    """Temps moyen par question (essais ratés compris) et RAM du modèle actuel."""
    with connect() as db:
        row = db.execute("""
            SELECT COALESCE(SUM(question_count), 0) AS question_count,
                   ROUND(SUM(seconds) / NULLIF(SUM(question_count), 0), 1) AS seconds_per_question,
                   ROUND(AVG(attempts), 2) AS average_attempts
            FROM job_extracts WHERE status IN ('done', 'failed') AND model = ?
        """, (ollama.MODEL,)).fetchone()
    return dict(row) | {"model": ollama.MODEL, "model_memory_mb": ollama.loaded_memory_mb()}
