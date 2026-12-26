import pymupdf
import pytest

from app.pdf import UnreadablePdf, read_pdf
from tests.conftest import ENGLISH, FRENCH, make_pdf


def chapters(result):
    return [extract["chapter"] for extract in result["extracts"]]


def test_chapters_come_from_the_table_of_contents():
    toc = [[1, "Introduction", 2], [1, "Les services", 3], [2, "Contrat", 4]]
    result = read_pdf(make_pdf([FRENCH] * 4, toc))
    assert chapters(result) == ["Début du document", "Introduction", "Les services", "Les services"]
    assert [extract["page"] for extract in result["extracts"]] == [1, 2, 3, 4]


def test_single_top_level_title_uses_second_level():
    toc = [[1, "Cours SOA", 1], [2, "Partie A", 1], [2, "Partie B", 2]]
    assert chapters(read_pdf(make_pdf([FRENCH] * 2, toc))) == ["Partie A", "Partie B"]


def test_without_table_of_contents_pages_are_grouped_by_five():
    result = read_pdf(make_pdf([FRENCH] * 7))
    assert chapters(result) == ["Pages 1 à 5"] * 5 + ["Pages 6 à 7"] * 2


def test_almost_empty_pages_are_skipped_but_numbers_stay_correct():
    result = read_pdf(make_pdf(["Titre", FRENCH, "", FRENCH]))
    assert [extract["page"] for extract in result["extracts"]] == [2, 4]
    assert result["page_count"] == 4


def test_ligatures_are_split():
    pdf = pymupdf.open()
    pdf.new_page().insert_htmlbox(pymupdf.Rect(50, 50, 550, 750), "Il faut modi\ufb01er le \ufb01chier. " * 10)
    text = read_pdf(pdf.tobytes())["extracts"][0]["text"]
    assert "modifier le fichier" in text


@pytest.mark.parametrize("text, language", [(FRENCH, "fr"), (ENGLISH, "en")])
def test_language(text, language):
    assert read_pdf(make_pdf([text]))["language"] == language


@pytest.mark.parametrize("content, message", [
    (b"bonjour", "pas un PDF"),
    (b"", "pas un PDF"),
    (make_pdf([""]), "scan"),
    (make_pdf([FRENCH], encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"), "mot de passe"),
])
def test_unusable_files(content, message):
    with pytest.raises(UnreadablePdf, match=message):
        read_pdf(content)
