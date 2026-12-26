"""Document Service : importe les PDF de cours et stocke leurs extraits."""
import hashlib
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.db import DATA_DIR, connect, init_db
from app.events import now, save_event, start_publisher
from app.pdf import UnreadablePdf, read_pdf

DEMO_DIR = Path(os.getenv("DEMO_DIR", "/demo"))
LOAD_DEMO = os.getenv("LOAD_DEMO", "true") == "true"


class Document(BaseModel):
    id: int
    title: str
    filename: str
    language: str
    page_count: int
    extract_count: int
    created_at: str


class Extract(BaseModel):
    id: int
    document_id: int
    page: int
    chapter: str
    text: str


@asynccontextmanager
async def lifespan(app):
    init_db()
    load_demo()
    stop_publisher = start_publisher()
    yield
    stop_publisher.set()


app = FastAPI(
    title="Document Service",
    description="Importe les PDF de cours, les découpe par page et détecte leur langue.",
    lifespan=lifespan,
)

SELECT_DOCUMENTS = """
    SELECT d.id, d.title, d.filename, d.language, d.page_count, d.created_at,
           (SELECT COUNT(*) FROM extracts e WHERE e.document_id = d.id) AS extract_count
    FROM documents d
"""


def find_document(document_id: int) -> dict:
    with connect() as db:
        row = db.execute(SELECT_DOCUMENTS + " WHERE d.id = ?", (document_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Document introuvable.")
    return dict(row)


def pdf_path(sha256: str) -> Path:
    return DATA_DIR / "files" / f"{sha256}.pdf"


def store_document(content: bytes, result: dict, filename: str, title: str, notify: bool = True) -> int:
    """Enregistre ensemble le document, ses extraits et l'événement."""
    sha256 = hashlib.sha256(content).hexdigest()
    pdf_path(sha256).write_bytes(content)
    with connect() as db:
        document_id = db.execute(
            "INSERT INTO documents (title, filename, sha256, language, page_count, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (title, filename, sha256, result["language"], result["page_count"], now()),
        ).lastrowid
        for extract in result["extracts"]:
            extract["extract_id"] = db.execute(
                "INSERT INTO extracts (document_id, page, chapter, text) VALUES (?, ?, ?, ?)",
                (document_id, extract["page"], extract["chapter"], extract["text"]),
            ).lastrowid
        if notify:
            save_event(db, "DocumentImported", {
                "document_id": document_id,
                "title": title,
                "language": result["language"],
                "extracts": result["extracts"],
            })
    return document_id


def load_demo():
    """Premier démarrage : ajoute le cours de démo, sans lancer de génération.

    Ses questions sont déjà prêtes : le Quiz Service les charge de son côté.
    """
    demo = DEMO_DIR / "cours_soa.pdf"
    with connect() as db:
        is_empty = db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
    if LOAD_DEMO and is_empty and demo.exists():
        content = demo.read_bytes()
        store_document(content, read_pdf(content), demo.name, "Introduction à la SOA", notify=False)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/documents", status_code=201, response_model=Document)
def import_document(file: UploadFile = File(...), title: str = Form("")):
    """Importe un PDF, puis publie DocumentImported pour lancer la génération."""
    content = file.file.read()
    sha256 = hashlib.sha256(content).hexdigest()
    with connect() as db:
        if db.execute("SELECT 1 FROM documents WHERE sha256 = ?", (sha256,)).fetchone():
            raise HTTPException(409, "Ce PDF est déjà importé.")
    try:
        result = read_pdf(content)
    except UnreadablePdf as error:
        raise HTTPException(422, str(error))

    filename = Path(file.filename or "cours.pdf").name
    document_id = store_document(content, result, filename, title.strip() or Path(filename).stem)
    return find_document(document_id)


@app.get("/documents", response_model=list[Document])
def list_documents():
    with connect() as db:
        return [dict(row) for row in db.execute(SELECT_DOCUMENTS + " ORDER BY d.id DESC")]


@app.get("/documents/{document_id}", response_model=Document)
def get_document(document_id: int):
    return find_document(document_id)


@app.get("/documents/{document_id}/extracts", response_model=list[Extract])
def list_extracts(document_id: int, page: int | None = None):
    """Extraits du document, ou d'une seule page avec ?page=14."""
    find_document(document_id)
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM extracts WHERE document_id = ? AND (? IS NULL OR page = ?) ORDER BY page",
            (document_id, page, page),
        )
        return [dict(row) for row in rows]


@app.get("/documents/{document_id}/file", response_class=FileResponse)
def get_file(document_id: int):
    """PDF d'origine, pour ouvrir la page source d'une question."""
    find_document(document_id)
    with connect() as db:
        sha256 = db.execute("SELECT sha256 FROM documents WHERE id = ?", (document_id,)).fetchone()["sha256"]
    return FileResponse(pdf_path(sha256), media_type="application/pdf", content_disposition_type="inline")
