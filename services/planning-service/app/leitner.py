"""Méthode de Leitner : cinq boîtes, de plus en plus espacées.

- Une nouvelle question part de la boîte 1.
- Bonne réponse à la date prévue (ou après) : la question monte d'une boîte.
- Bonne réponse en avance : rien ne change, réviser dix fois le même jour
  ne prouve pas que l'on se souviendra dans une semaine.
- Mauvaise réponse : retour en boîte 1.
"""
from datetime import date, timedelta

DAYS_BEFORE_REVIEW = {1: 1, 2: 2, 3: 4, 4: 7, 5: 15}
LAST_BOX = 5


def next_review(box: int, due: date, correct: bool, today: date) -> tuple[int, date]:
    """Renvoie la nouvelle boîte et la prochaine date de révision."""
    if not correct:
        box = 1
    elif today >= due:
        box = min(box + 1, LAST_BOX)
    else:
        return box, due
    return box, today + timedelta(days=DAYS_BEFORE_REVIEW[box])
