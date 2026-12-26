"""Transforme un extrait de cours en QCM vérifiés."""
import logging
import random
import re

from langdetect import DetectorFactory, LangDetectException, detect_langs
from pydantic import BaseModel, Field, ValidationError

from app import ollama

DetectorFactory.seed = 0
log = logging.getLogger("uvicorn.error")
QUESTIONS_PER_EXTRACT = 2
MAX_ATTEMPTS = 3
MAX_CHARACTERS = 3000  # le début de la page suffit et tient dans la mémoire du modèle

LANGUAGES = {"fr": "français", "en": "English", "ar": "العربية", "es": "español", "de": "Deutsch"}

PROMPT_FR = """Tu es un professeur. Écris {count} questions à choix multiples sur cet extrait de cours.

Règles :
- Écris tout en français.
- Utilise seulement les informations de l'extrait.
- Chaque question porte sur une idée différente et se comprend sans lire l'extrait.
- Donne une seule bonne réponse (correct_answer) et trois réponses fausses mais crédibles (wrong_answers).
- Les réponses sont courtes et de longueur semblable.

Extrait du chapitre « {chapter} » :
{text}"""

PROMPT_OTHER = """You are a teacher. Write {count} multiple-choice questions about this course extract.

Rules:
- Write everything in this language: {language}.
- Use only information from the extract.
- Each question covers a different idea and makes sense without reading the extract.
- Give one correct answer (correct_answer) and three wrong but plausible answers (wrong_answers).
- Answers are short and of similar length.

Extract from chapter "{chapter}":
{text}"""


class RawQuestion(BaseModel):
    """Format demandé au modèle."""
    question: str = Field(min_length=10)
    correct_answer: str = Field(min_length=1)
    wrong_answers: list[str] = Field(min_length=3, max_length=3)


class RawQuiz(BaseModel):
    questions: list[RawQuestion] = Field(min_length=QUESTIONS_PER_EXTRACT, max_length=QUESTIONS_PER_EXTRACT)


class InvalidAnswer(ValueError):
    """La réponse du modèle ne respecte pas le format ou la langue."""


def build_prompt(text: str, chapter: str, language: str) -> str:
    template = PROMPT_FR if language == "fr" else PROMPT_OTHER
    return template.format(
        count=QUESTIONS_PER_EXTRACT,
        language=LANGUAGES.get(language, language),
        chapter=chapter,
        text=text[:MAX_CHARACTERS],
    )


def check_language(questions: list[RawQuestion], expected: str):
    text = " ".join(f"{q.question} {q.correct_answer} {' '.join(q.wrong_answers)}" for q in questions)
    try:
        found = [result.lang for result in detect_langs(text)]
    except LangDetectException:
        found = []
    if expected not in found:
        raise InvalidAnswer(f"langue {found} au lieu de {expected}")


def clean_choice(choice: str) -> str:
    """Nettoie un choix écrit par le modèle : « 1. Texte, » devient « Texte »."""
    return re.sub(r"^\s*(\d|[A-Da-d])[.)]\s+", "", choice).rstrip(" ,;\n").strip()


def is_bad_choice(choice: str) -> bool:
    """Repère les défauts vus avec le petit modèle qwen2.5:1.5b."""
    return (
        choice == ""
        or len(choice) > 200
        or re.fullmatch(r"[a-z]+(_[a-z]+)+", choice) is not None  # nom de champ, comme answer_type
        or re.search(r"bonne réponse|correct answer", choice, re.IGNORECASE) is not None
    )


def parse_answer(answer: str, language: str) -> list[dict]:
    """Vérifie la réponse du modèle et mélange les choix."""
    try:
        questions = RawQuiz.model_validate_json(answer).questions
    except ValidationError as error:
        raise InvalidAnswer(f"JSON invalide : {error.errors()[0]['msg']}")
    if len({q.question.strip().lower() for q in questions}) < len(questions):
        raise InvalidAnswer("questions identiques")

    result = []
    for q in questions:
        choices = [clean_choice(choice) for choice in [q.correct_answer, *q.wrong_answers]]
        if any(is_bad_choice(choice) for choice in choices):
            raise InvalidAnswer("choix inutilisable")
        if len({choice.lower() for choice in choices}) < 4:
            raise InvalidAnswer("choix identiques")
        correct = choices[0]
        random.shuffle(choices)
        result.append({
            "question": q.question.strip(),
            "choices": choices,
            "correct_index": choices.index(correct),
        })
    check_language(questions, language)
    return result


def generate_questions(text: str, chapter: str, language: str) -> tuple[list[dict], int]:
    """Renvoie les questions et le nombre d'essais. Échoue après MAX_ATTEMPTS."""
    prompt = build_prompt(text, chapter, language)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            # On augmente la température à chaque essai pour changer de réponse
            answer = ollama.generate(prompt, RawQuiz.model_json_schema(), temperature=0.2 * attempt)
            return parse_answer(answer, language), attempt
        except ValueError as error:
            last_error = error
            log.warning("Essai %d/%d refusé : %s", attempt, MAX_ATTEMPTS, error)
    raise InvalidAnswer(str(last_error))

