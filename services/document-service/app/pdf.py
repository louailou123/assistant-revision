"""Lecture d'un PDF : texte par page, chapitre de chaque page, langue."""
import re

import pymupdf
from langdetect import DetectorFactory, LangDetectException, detect

DetectorFactory.seed = 0  # même texte, même résultat
MIN_CHARACTERS = 100      # en dessous : page de titre ou image, sans intérêt pour un QCM
# Sépare les lettres collées par certaines polices : « ﬁ » devient « fi »
TEXT_FLAGS = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
PAGES_PER_BLOCK = 5       # découpage quand le PDF n'a ni sommaire ni titres « Chapitre N »
# « CHAPITRE 3 » seul sur sa ligne, ou « Chapitre 3 : Virtualisation ».
# Une phrase comme « Chapitre 3 montre que... » n'est pas un titre.
HEADING = re.compile(r"(?:chapitre|chapter)\s+(\d+|[ivxlc]+)\s*(?:[:.\-–—]\s*(.*))?", re.IGNORECASE)


class UnreadablePdf(Exception):
    """Le fichier ne peut pas être utilisé. Le message est montré à l'étudiant."""


def clean(text: str) -> str:
    # SQLite et JSON n'aiment pas les caractères de contrôle laissés par certains PDF
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", text)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def find_chapters(pdf, texts: list[str]) -> dict[int, str]:
    """Associe chaque page à un chapitre : {1: "Introduction", 2: ...}."""
    return chapters_from_toc(pdf) or chapters_from_headings(texts) or chapters_by_block(pdf.page_count)


def chapters_from_toc(pdf) -> dict[int, str]:
    """Utilise le sommaire intégré au PDF : liste de [niveau, titre, page]."""
    toc = [(level, clean(title), page) for level, title, page in pdf.get_toc() if page > 0 and title.strip()]
    for wanted_level in (1, 2):
        starts = [(page, title) for level, title, page in toc if level == wanted_level]
        if len(starts) > 1:  # un seul titre au niveau 1 = titre du cours : on descend
            chapters = {}
            for page in range(1, pdf.page_count + 1):
                started = [title for start, title in starts if start <= page]
                chapters[page] = started[-1] if started else "Début du document"
            return chapters
    return {}


def chapters_from_headings(texts: list[str]) -> dict[int, str]:
    """Cherche les titres « Chapitre N » dans le texte des pages.

    Un chapitre peut commencer au milieu d'une page : la page reçoit alors
    le chapitre qui y occupe le plus de texte.
    """
    lines = [(page, line) for page, text in enumerate(texts, start=1) for line in text.split("\n")]
    current = "Début du document"
    found = set()
    sizes = {page: {} for page in range(1, len(texts) + 1)}  # {page: {chapitre: nombre de caractères}}
    for index, (page, line) in enumerate(lines):
        heading = HEADING.fullmatch(line)
        if heading and not re.search(r"\.{3,}\s*\d+$", line):  # « Titre ...... 12 » = ligne de sommaire
            next_line = lines[index + 1][1] if index + 1 < len(lines) else ""
            current = f"{heading[1]}. {heading[2] or next_line}".strip()
            found.add(current)
        sizes[page][current] = sizes[page].get(current, 0) + len(line)
    if len(found) < 2:
        return {}
    return {page: max(size, key=size.get) for page, size in sizes.items()}


def chapters_by_block(page_count: int) -> dict[int, str]:
    chapters = {}
    for page in range(1, page_count + 1):
        first = (page - 1) // PAGES_PER_BLOCK * PAGES_PER_BLOCK + 1
        last = min(first + PAGES_PER_BLOCK - 1, page_count)
        chapters[page] = f"Pages {first} à {last}"
    return chapters


def read_pdf(content: bytes) -> dict:
    try:
        pdf = pymupdf.open(stream=content, filetype="pdf")
    except Exception:
        raise UnreadablePdf("Ce fichier n'est pas un PDF lisible.")
    with pdf:
        if pdf.needs_pass:
            raise UnreadablePdf("Ce PDF est protégé par un mot de passe.")
        texts = [clean(page.get_text(flags=TEXT_FLAGS)) for page in pdf]
        chapters = find_chapters(pdf, texts)
        extracts = []
        for number, text in enumerate(texts, start=1):
            if len(text) >= MIN_CHARACTERS:
                extracts.append({"page": number, "chapter": chapters[number], "text": text})
        page_count = pdf.page_count

    if not extracts:
        raise UnreadablePdf("Aucun texte trouvé : ce PDF est peut-être un scan.")
    try:
        language = detect("\n".join(extract["text"] for extract in extracts)[:20000])
    except LangDetectException:
        raise UnreadablePdf("Le texte de ce PDF est illisible.")
    return {"page_count": page_count, "language": language, "extracts": extracts}
