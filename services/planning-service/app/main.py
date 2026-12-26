"""Planning Service : points faibles par chapitre et dates de révision."""
import json
import os
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from pydantic import BaseModel

from app.db import connect, init_db
from app.events import start_consumer
from app.leitner import next_review

TIMEZONE = ZoneInfo(os.getenv("TIMEZONE") or "Africa/Algiers")
WEAK_BELOW = 60  # un chapitre est faible sous 60 % de réussite
DEMO_DIR = Path(os.getenv("DEMO_DIR", "/demo"))
LOAD_DEMO = os.getenv("LOAD_DEMO", "true") == "true"


class Due(BaseModel):
    day: date
    total: int               # nombre de questions à revoir ce jour-là
    question_ids: list[int]  # les plus urgentes, à envoyer à POST /quizzes


class Chapter(BaseModel):
    document_id: int
    document_title: str
    chapter: str
    question_count: int
    success_rate: int            # % de questions réussies à la dernière réponse
    is_weak: bool
    pages_to_review: list[int]   # pages des questions ratées


class PlannedChapter(BaseModel):
    document_id: int
    document_title: str
    chapter: str
    question_count: int


class PlannedDay(BaseModel):
    day: date
    total: int
    chapters: list[PlannedChapter]


class Card(BaseModel):
    question_id: int
    document_id: int
    document_title: str
    chapter: str
    page: int
    box: int
    due_date: date
    last_correct: bool
    answer_count: int


def today() -> date:
    return datetime.now(TIMEZONE).date()


def update_cards(db, event: dict):
    """Réception de QuizCompleted : déplace chaque question dans la bonne boîte."""
    # Date du quiz, et non de la réception : le service a pu être arrêté entre-temps
    day = datetime.fromisoformat(event["occurred_at"]).astimezone(TIMEZONE).date()
    for answer in event["data"]["answers"]:
        card = db.execute("SELECT * FROM cards WHERE question_id = ?", (answer["question_id"],)).fetchone()
        box, due = (card["box"], date.fromisoformat(card["due_date"])) if card else (1, day)
        box, due = next_review(box, due, answer["correct"], day)
        db.execute(
            "INSERT INTO cards VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)"
            " ON CONFLICT (question_id) DO UPDATE SET box = excluded.box, due_date = excluded.due_date,"
            " last_correct = excluded.last_correct, answer_count = answer_count + 1",
            (answer["question_id"], answer["document_id"], answer["document_title"], answer["chapter"],
             answer["page"], box, due.isoformat(), answer["correct"]),
        )


def load_demo():
    """Premier démarrage : rejoue des quiz des jours précédents, pour avoir des révisions à montrer."""
    demo = DEMO_DIR / "demo" / "history.json"
    with connect() as db:
        is_empty = db.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 0
        if LOAD_DEMO and is_empty and demo.exists():
            for quiz in json.loads(demo.read_text(encoding="utf-8")):
                day = datetime.now(TIMEZONE) - timedelta(days=quiz["days_ago"])
                update_cards(db, {"occurred_at": day.isoformat(), "data": quiz})


@asynccontextmanager
async def lifespan(app):
    init_db()
    load_demo()
    start_consumer("planning.quiz-completed", update_cards)
    yield


app = FastAPI(
    title="Planning Service",
    description="Calcule les points faibles et planifie les révisions avec la méthode de Leitner.",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/due", response_model=Due)
def get_due(day: date | None = None, limit: int = 10):
    """Questions à revoir aujourd'hui. `day` permet de simuler une autre date."""
    day = day or today()
    with connect() as db:
        rows = db.execute(
            "SELECT question_id FROM cards WHERE due_date <= ? ORDER BY box, due_date, question_id",
            (day.isoformat(),),
        ).fetchall()
    return {"day": day, "total": len(rows), "question_ids": [row["question_id"] for row in rows[:limit]]}


@app.get("/schedule", response_model=list[PlannedDay])
def get_schedule():
    """Planning par jour. Les révisions en retard sont comptées aujourd'hui."""
    with connect() as db:
        rows = db.execute("""
            SELECT MAX(due_date, ?) AS day, document_id, document_title, chapter, COUNT(*) AS question_count
            FROM cards GROUP BY 1, document_id, chapter ORDER BY 1, document_id, MIN(page)
        """, (today().isoformat(),)).fetchall()
    schedule = []
    for day, group in groupby(rows, key=lambda row: row["day"]):
        chapters = [dict(row) for row in group]
        schedule.append({"day": day, "chapters": chapters,
                         "total": sum(chapter["question_count"] for chapter in chapters)})
    return schedule


@app.get("/progress", response_model=list[Chapter])
def get_progress():
    """Réussite de chaque chapitre, du plus faible au plus fort."""
    with connect() as db:
        rows = db.execute("SELECT * FROM cards ORDER BY document_id, chapter, page").fetchall()
    chapters = []
    for (document_id, chapter), group in groupby(rows, key=lambda row: (row["document_id"], row["chapter"])):
        cards = list(group)
        success_rate = round(100 * sum(card["last_correct"] for card in cards) / len(cards))
        chapters.append({
            "first_page": cards[0]["page"],  # ordre du cours : « 10. » doit venir après « 2. »
            "document_id": document_id,
            "document_title": cards[0]["document_title"],
            "chapter": chapter,
            "question_count": len(cards),
            "success_rate": success_rate,
            "is_weak": success_rate < WEAK_BELOW,
            "pages_to_review": sorted({card["page"] for card in cards if not card["last_correct"]}),
        })
    return sorted(chapters, key=lambda chapter: (chapter["success_rate"], chapter["document_id"], chapter["first_page"]))


@app.get("/weak-points", response_model=list[Chapter])
def get_weak_points():
    """Chapitres sous 60 % de réussite, avec les pages à relire."""
    return [chapter for chapter in get_progress() if chapter["is_weak"]]


@app.get("/cards", response_model=list[Card])
def list_cards():
    """Boîte et prochaine date de chaque question."""
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM cards ORDER BY box, due_date, question_id")]
