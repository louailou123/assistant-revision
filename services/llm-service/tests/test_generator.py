import json

import pytest

from app.generator import InvalidAnswer, build_prompt, generate_questions, parse_answer
from tests.conftest import GOOD, raw_question


def quiz(*questions):
    return json.dumps({"questions": questions}, ensure_ascii=False)


def test_correct_index_follows_the_shuffled_choices():
    positions = set()
    for _ in range(50):
        first = parse_answer(GOOD, "fr")[0]
        assert first["choices"][first["correct_index"]] == "Un contrat de service"
        assert len(first["choices"]) == 4
        positions.add(first["correct_index"])
    assert len(positions) > 1  # la bonne réponse n'est pas toujours au même endroit


Q1, Q2 = json.loads(GOOD)["questions"]


@pytest.mark.parametrize("answer, message", [
    ("pas du json", "JSON invalide"),
    (GOOD[:80], "JSON invalide"),
    (quiz(Q1), "JSON invalide"),
    (quiz(Q1, Q1), "questions identiques"),
    (quiz(Q1, Q2 | {"wrong_answers": ["a", "b"]}), "JSON invalide"),
    (quiz(Q1, Q2 | {"wrong_answers": ["a", "A ", "b"]}), "choix identiques"),
    (quiz(Q1, Q2 | {"wrong_answers": ["a", " ", "b"]}), "choix inutilisable"),
    (quiz(Q1, Q2 | {"wrong_answers": ["a", "answer_type", "b"]}), "choix inutilisable"),
    (quiz(Q1, Q2 | {"wrong_answers": ["a", "La bonne réponse explique que...", "b"]}), "choix inutilisable"),
    (quiz(Q1, Q2 | {"wrong_answers": ["a", "x" * 201, "b"]}), "choix inutilisable"),
])
def test_bad_answers_are_refused(answer, message):
    with pytest.raises(InvalidAnswer, match=message):
        parse_answer(answer, "fr")


def test_numbering_is_removed():
    numbered = Q2 | {"wrong_answers": ["1. Pour ralentir", "b) Pour partager", "404 erreurs"]}
    choices = parse_answer(quiz(Q1, numbered), "fr")[1]["choices"]
    assert {"Pour ralentir", "Pour partager", "404 erreurs"} < set(choices)


def test_wrong_language_is_refused():
    english = quiz(
        raw_question("Which element describes the operations offered by a service?", "A service contract",
                     ["A shared database", "A configuration file", "A simple web page"]),
        raw_question("Why does each service own its database?", "To stay independent from the others",
                     ["To slow down the exchanges", "To share every table", "To avoid all the backups"]),
    )
    assert parse_answer(english, "en")
    with pytest.raises(InvalidAnswer, match="langue"):
        parse_answer(english, "fr")


def test_retry_until_the_answer_is_valid(answers):
    answers += ["pas du json", GOOD]
    questions, attempts = generate_questions("texte", "Chapitre", "fr")
    assert len(questions) == 2 and attempts == 2


def test_stops_after_three_attempts(answers):
    answers += ["non"] * 4
    with pytest.raises(InvalidAnswer):
        generate_questions("texte", "Chapitre", "fr")
    assert len(answers) == 1


def test_prompt_language_and_length():
    assert "en français" in build_prompt("texte", "Intro", "fr")
    assert "English" in build_prompt("text", "Intro", "en")
    assert len(build_prompt("a" * 50000, "Intro", "fr")) < 4000


def test_trailing_punctuation_is_removed_from_choices():
    assert generator.clean_choice("Gérer les périphériques, ") == "Gérer les périphériques"
    assert generator.clean_choice("2. Nova ;") == "Nova"
