"""Bac à sable commun aux outils : résolution sûre des chemins et erreurs lisibles."""
from __future__ import annotations

import functools
import json
import os
import threading
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Callable, Iterable, Iterator


class ErreurOutil(Exception):
    """Erreur prévue, renvoyée telle quelle au modèle."""


class AccesRefuse(ErreurOutil):
    """Tentative de sortie du bac à sable ou opération interdite."""


def chemin_sur(racine: Path, relatif: str) -> Path:
    """Résout `relatif` sous `racine` et refuse tout ce qui pourrait en sortir."""
    if not isinstance(relatif, str) or not relatif.strip():
        raise AccesRefuse("Chemin vide.")
    if "\x00" in relatif:
        raise AccesRefuse("Caractère nul interdit dans un chemin.")
    if (
        PurePosixPath(relatif).is_absolute()
        or PureWindowsPath(relatif).is_absolute()
        or PureWindowsPath(relatif).drive
        or relatif.startswith(("/", "\\", "~"))
    ):
        raise AccesRefuse(f"Chemin absolu interdit : {relatif}")
    if ".." in PurePosixPath(relatif.replace("\\", "/")).parts:
        raise AccesRefuse(f"Remontée de dossier (..) interdite : {relatif}")

    base = racine.resolve()
    cible = (base / relatif).resolve()  # suit les liens symboliques
    if not cible.is_relative_to(base):
        raise AccesRefuse(f"Chemin hors du dossier autorisé : {relatif}")
    return cible


def verifier_extension(chemin: Path, extensions: Iterable[str]) -> None:
    autorisees = sorted({e.lower() for e in extensions})
    if chemin.suffix.lower() not in autorisees:
        raise AccesRefuse(
            f"Extension non autorisée : {chemin.suffix or '(aucune)'} "
            f"(autorisées : {', '.join(autorisees)})"
        )


_registre = threading.Lock()
_verrous: dict[str, threading.Lock] = {}


@contextmanager
def verrou_fichiers(*chemins: Path) -> Iterator[None]:
    """ToolNode exécute en parallèle les appels d'un même tour : une seule opération à la fois par fichier."""
    cles = sorted({os.path.normcase(str(c.resolve())) for c in chemins})  # ordre fixe : pas d'interblocage
    with _registre:
        verrous = [_verrous.setdefault(cle, threading.Lock()) for cle in cles]
    with ExitStack() as pile:
        for verrou in verrous:
            pile.enter_context(verrou)
        yield


def remplacer_atomiquement(chemin: Path, ecrire: Callable[[Path], Any]) -> None:
    """Écrit dans un fichier temporaire voisin puis le substitue : jamais de fichier à moitié écrit."""
    temporaire = chemin.with_name(f".{chemin.name}.{uuid.uuid4().hex}.tmp")
    try:
        ecrire(temporaire)
        os.replace(temporaire, chemin)
    finally:
        temporaire.unlink(missing_ok=True)


def relatif_a(racine: Path, chemin: Path) -> str:
    rel = chemin.resolve().relative_to(racine.resolve()).as_posix()
    return rel or "."


def en_json(valeur: Any) -> str:
    return json.dumps(valeur, ensure_ascii=False, default=str)


def erreurs_en_texte(fonction: Callable[..., str]) -> Callable[..., str]:
    """Un outil ne lève jamais : l'erreur devient un message que le modèle peut lire."""

    @functools.wraps(fonction)
    def enveloppe(*args: Any, **kwargs: Any) -> str:
        try:
            return fonction(*args, **kwargs)
        except AccesRefuse as erreur:
            return f"Refusé : {erreur}"
        except ErreurOutil as erreur:
            return f"Erreur : {erreur}"
        except PermissionError:
            return (
                "Erreur : fichier verrouillé par un autre programme (ouvert dans Excel, "
                "synchronisation OneDrive…). Demande à l'utilisateur de le fermer, puis réessaie."
            )
        except Exception as erreur:  # dernier filet : l'agent ne doit pas s'arrêter
            return f"Erreur inattendue ({type(erreur).__name__}) : {erreur}"

    return enveloppe


def marquer(outil: Any, *, ecriture: bool, validation_humaine: bool) -> Any:
    """Métadonnées lues par le compilateur pour décider d'une validation humaine."""
    outil.metadata = {
        **(outil.metadata or {}),
        "ecriture": ecriture,
        "validation_humaine": ecriture and validation_humaine,
    }
    return outil
