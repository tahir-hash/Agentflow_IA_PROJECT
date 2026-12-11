"""Diffusion en direct des événements d'une exécution vers les clients SSE."""
from __future__ import annotations

import threading
from typing import Iterable, Optional

EVENEMENTS_FINAUX = {"end", "erreur"}


class Canal:
    """Les événements d'une exécution, dans l'ordre. Plusieurs lecteurs peuvent suivre le même canal ;
    chacun garde sa position et attend la suite."""

    def __init__(self, evenements: Iterable[dict] = ()):
        self.evenements: list[dict] = list(evenements)
        self.termine = any(e.get("type") in EVENEMENTS_FINAUX for e in self.evenements)
        self._condition = threading.Condition()

    def publier(self, evenement: dict) -> None:
        with self._condition:
            self.evenements.append(evenement)
            if evenement.get("type") in EVENEMENTS_FINAUX:
                self.termine = True
            self._condition.notify_all()

    def suite(self, position: int, delai: float) -> tuple[list[dict], bool]:
        """Les événements à partir de `position` ; attend au plus `delai` secondes s'il n'y en a pas."""
        with self._condition:
            self._condition.wait_for(lambda: len(self.evenements) > position or self.termine, timeout=delai)
            return self.evenements[position:], self.termine


class Registre:
    def __init__(self):
        self._canaux: dict[str, Canal] = {}
        self._verrou = threading.Lock()

    def ouvrir(self, run_id: str, evenements: Iterable[dict] = ()) -> Canal:
        with self._verrou:
            canal = self._canaux.get(run_id)
            if canal is None or canal.termine:
                canal = self._canaux[run_id] = Canal(evenements)
            return canal

    def obtenir(self, run_id: str) -> Optional[Canal]:
        with self._verrou:
            return self._canaux.get(run_id)
