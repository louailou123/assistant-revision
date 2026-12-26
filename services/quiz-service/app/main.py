"""Quiz Service : banque de questions, sessions de quiz, correction et scores."""
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException

from app.db import connect, init_db
from app.events import now, save_event, start_consumer, start_publisher
from app.schemas import (
    CorrectedQuestion, CorrectedQuiz, NewQuiz, OpenQuiz, Question, QuizSummary, Submission,
)

DEMO_DIR = Path(os.getenv("DEMO_DIR", "/demo"))
LOAD_DEMO = os.getenv("LOAD_DEMO", "true") == "true"


def store_questions(db, data: dict):
    """Réception de QuestionsGenerated : ajoute les questions à la banque."""
    for question in data["questions"]:
        if len(question["choices"]) != 4:
            raise ValueError("une question doit avoir 4 choix")
        db.execute(
            "INSERT INTO questions (document_id, document_title, page, chapter, question, choices, correct_index)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (data["document_id"], data["document_title"], data["page"], data["chapter"],
             question["question"], json.dumps(question["choices"], ensure_ascii=False),
             question["correct_index"]),
        )


def load_demo():
    """Premier démarrage : charge des questions déjà prêtes, au cas où le modèle est lent."""
    demo = DEMO_DIR / "demo" / "questions.json"
    with connect() as db:
        is_empty = db.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0
        if LOAD_DEMO and is_empty and demo.exists():
            for page in json.loads(demo.read_text(encoding="utf-8")):
                store_questions(db, page)


@asynccontextmanager
async def lifespan(app):
    init_db()
    load_demo()
    stop_publisher = start_publisher()
    start_consumer("quiz.questions-generated", store_questions)
    yield
    stop_publisher.set()


app = FastAPI(
    title="Quiz Service",
    description="Banque de questions, sessions de quiz et correction. "
                "La bonne réponse n'est jamais envoyée avant la soumission.",
    lifespan=lifespan,
)


def load_quiz(db, quiz_id: int) -> OpenQuiz | CorrectedQuiz:
    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if quiz is None:
        raise HTTPException(404, "Quiz introuvable.")
    rows = db.execute("""
        SELECT q.*, qq.chosen_index, qq.is_correct
        FROM quiz_questions qq JOIN questions q ON q.id = qq.question_id
        WHERE qq.quiz_id = ? ORDER BY qq.position
    """, (quiz_id,)).fetchall()
    questions = [dict(row) | {"choices": json.loads(row["choices"])} for row in rows]
    summary = dict(quiz) | {"total": len(questions)}

    if quiz["submitted_at"] is None:  # en cours : Question ne contient pas la bonne réponse
        return OpenQuiz(**summary, questions=[Question(**q) for q in questions])
    return CorrectedQuiz(**summary, questions=[CorrectedQuestion(**q) for q in questions])


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/questions", response_model=list[Question])
def list_questions(document_id: int | None = None):
    """Banque de questions, sans les bonnes réponses."""
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM questions WHERE ? IS NULL OR document_id = ? ORDER BY id",
            (document_id, document_id),
        )
        return [dict(row) | {"choices": json.loads(row["choices"])} for row in rows]


def choose_questions(db, request: NewQuiz) -> list[int]:
    if request.question_ids is not None:  # révision : questions demandées par le planning
        wanted = list(dict.fromkeys(request.question_ids))  # sans doublon, même ordre
        known = {row["id"] for row in db.execute("SELECT id FROM questions")}
        return [question_id for question_id in wanted if question_id in known]
    # Quiz normal : d'abord les questions les moins souvent posées, puis au hasard
    rows = db.execute("""
        SELECT q.id FROM questions q
        LEFT JOIN quiz_questions qq ON qq.question_id = q.id AND qq.is_correct IS NOT NULL
        WHERE q.document_id = ? AND (? IS NULL OR q.chapter = ?)
        GROUP BY q.id ORDER BY COUNT(qq.quiz_id), RANDOM() LIMIT ?
    """, (request.document_id, request.chapter, request.chapter, request.count))
    return [row["id"] for row in rows]


@app.post("/quizzes", status_code=201, response_model=OpenQuiz)
def create_quiz(request: NewQuiz):
    """Crée une session. Révision : envoyer les question_ids donnés par GET /due du planning."""
    with connect() as db:
        question_ids = choose_questions(db, request)
        if not question_ids:
            raise HTTPException(404, "Aucune question disponible pour ce quiz.")
        quiz_id = db.execute("INSERT INTO quizzes (created_at) VALUES (?)", (now(),)).lastrowid
        db.executemany(
            "INSERT INTO quiz_questions (quiz_id, question_id, position) VALUES (?, ?, ?)",
            [(quiz_id, question_id, position) for position, question_id in enumerate(question_ids)],
        )
        return load_quiz(db, quiz_id)


@app.get("/quizzes", response_model=list[QuizSummary])
def list_quizzes():
    """Historique des sessions et des scores."""
    with connect() as db:
        rows = db.execute("""
            SELECT z.*, COUNT(qq.question_id) AS total
            FROM quizzes z JOIN quiz_questions qq ON qq.quiz_id = z.id
            GROUP BY z.id ORDER BY z.id DESC
        """)
        return [dict(row) for row in rows]


# CorrectedQuiz en premier : sinon FastAPI pourrait retirer la correction
@app.get("/quizzes/{quiz_id}", response_model=CorrectedQuiz | OpenQuiz)
def get_quiz(quiz_id: int):
    """Quiz en cours (sans réponses) ou corrigé s'il a été soumis."""
    with connect() as db:
        return load_quiz(db, quiz_id)


@app.post("/quizzes/{quiz_id}/submit", response_model=CorrectedQuiz)
def submit_quiz(quiz_id: int, submission: Submission):
    """Corrige le quiz, puis publie QuizCompleted. Une question sans réponse est fausse."""
    chosen = {answer.question_id: answer.choice_index for answer in submission.answers}
    with connect() as db:
        load_quiz(db, quiz_id)  # erreur 404 si le quiz n'existe pas
        rows = db.execute("""
            SELECT q.* FROM quiz_questions qq JOIN questions q ON q.id = qq.question_id
            WHERE qq.quiz_id = ? ORDER BY qq.position
        """, (quiz_id,)).fetchall()
        if len(chosen) != len(submission.answers) or not chosen.keys() <= {row["id"] for row in rows}:
            raise HTTPException(422, "Réponse en double ou question absente de ce quiz.")

        results = {row["id"]: chosen.get(row["id"]) == row["correct_index"] for row in rows}
        # La condition sur submitted_at empêche une deuxième soumission
        updated = db.execute(
            "UPDATE quizzes SET submitted_at = ?, score = ? WHERE id = ? AND submitted_at IS NULL",
            (now(), sum(results.values()), quiz_id),
        ).rowcount
        if updated == 0:
            raise HTTPException(409, "Ce quiz a déjà été soumis.")
        for question_id, is_correct in results.items():
            db.execute(
                "UPDATE quiz_questions SET chosen_index = ?, is_correct = ? WHERE quiz_id = ? AND question_id = ?",
                (chosen.get(question_id), is_correct, quiz_id, question_id),
            )
        save_event(db, "QuizCompleted", {
            "quiz_id": quiz_id,
            "answers": [{
                "question_id": row["id"],
                "document_id": row["document_id"],
                "document_title": row["document_title"],
                "chapter": row["chapter"],
                "page": row["page"],
                "correct": results[row["id"]],
            } for row in rows],
        })
        return load_quiz(db, quiz_id)
