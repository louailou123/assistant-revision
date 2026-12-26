"""Données échangées par l'API.

Règle importante : `correct_index` existe seulement dans CorrectedQuestion,
renvoyée après la soumission.
"""
from pydantic import BaseModel, Field, model_validator


class Question(BaseModel):
    """Question sans sa bonne réponse."""
    id: int
    document_id: int
    document_title: str
    chapter: str
    question: str
    choices: list[str]


class CorrectedQuestion(Question):
    page: int  # page source
    chosen_index: int | None
    correct_index: int
    is_correct: bool


class NewQuiz(BaseModel):
    """Deux façons de créer un quiz : par document, ou avec des questions précises."""
    document_id: int | None = None
    chapter: str | None = None
    count: int = Field(5, ge=1, le=20)
    question_ids: list[int] | None = Field(None, min_length=1, max_length=20)

    @model_validator(mode="after")
    def one_way_only(self):
        if (self.document_id is None) == (self.question_ids is None):
            raise ValueError("Donner soit document_id, soit question_ids.")
        return self


class QuizSummary(BaseModel):
    id: int
    created_at: str
    submitted_at: str | None
    score: int | None
    total: int


class OpenQuiz(QuizSummary):
    """Quiz en cours : aucune bonne réponse."""
    questions: list[Question]


class CorrectedQuiz(QuizSummary):
    questions: list[CorrectedQuestion]


class Answer(BaseModel):
    question_id: int
    choice_index: int = Field(ge=0, le=3)


class Submission(BaseModel):
    answers: list[Answer]
