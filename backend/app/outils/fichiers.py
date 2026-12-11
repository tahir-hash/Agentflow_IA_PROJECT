"""Tool02 — gestion de fichiers dans un dossier de travail."""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.securite import (
    AccesRefuse,
    ErreurOutil,
    chemin_sur,
    en_json,
    erreurs_en_texte,
    marquer,
    relatif_a,
    remplacer_atomiquement,
    verifier_extension,
    verrou_fichiers,
)

EXTENSIONS_BINAIRES = {".xlsx", ".xls", ".xlsm", ".docx", ".pdf", ".zip", ".png", ".jpg"}
MAX_ENTREES_LISTE = 200
MAX_OCTETS_ECRITURE = 1_000_000


class FsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root: str = Field(min_length=1, description="Dossier racine du bac à sable")
    extensions: list[str] = Field(default_factory=lambda: [".txt", ".csv", ".md", ".xlsx"])
    allow_write: bool = False
    allow_delete: bool = False
    human_review: bool = True
    max_octets_lecture: int = Field(20 * 1024, ge=1, le=1_000_000)

    @field_validator("extensions")
    @classmethod
    def _normaliser(cls, valeurs: list[str]) -> list[str]:
        resultat = []
        for v in valeurs:
            v = v.strip().lower()
            if not v.startswith(".") or len(v) < 2 or "/" in v or "\\" in v:
                raise ValueError(f"Extension invalide : {v!r} (attendu : .xlsx)")
            resultat.append(v)
        return resultat


def fabrique_fs(config: FsConfig) -> list[BaseTool]:
    racine = Path(config.root).resolve()

    def fichier_autorise(fichier: str, *, doit_exister: bool = True) -> Path:
        chemin = chemin_sur(racine, fichier)
        verifier_extension(chemin, config.extensions)
        if doit_exister and not chemin.is_file():
            raise ErreurOutil(f"Fichier introuvable : {fichier}")
        return chemin

    def dossier_existant(dossier: str) -> Path:
        chemin = chemin_sur(racine, dossier)
        if not chemin.is_dir():
            raise ErreurOutil(f"Dossier introuvable : {dossier}")
        return chemin

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def fs_lister(dossier: str = ".", motif: str = "*") -> str:
        """Liste les fichiers et sous-dossiers d'un dossier (non récursif).

        Args:
            dossier: Dossier relatif au dossier de travail ("." pour la racine).
            motif: Filtre de noms, ex. *.xlsx.
        """
        if any(s in motif for s in ("/", "\\", "..")):
            raise AccesRefuse(f"Motif interdit : {motif}")
        base = dossier_existant(dossier)
        entrees = []
        for chemin in sorted(base.glob(motif)):
            if chemin.name.startswith("."):
                continue
            if not chemin.resolve().is_relative_to(racine):  # lien symbolique sortant
                continue
            infos = chemin.stat()
            entrees.append(
                {
                    "nom": relatif_a(racine, chemin),
                    "type": "dossier" if chemin.is_dir() else "fichier",
                    "taille": None if chemin.is_dir() else infos.st_size,
                    "modifie": datetime.fromtimestamp(infos.st_mtime).isoformat(timespec="seconds"),
                }
            )
        tronque = len(entrees) > MAX_ENTREES_LISTE
        return en_json(
            {"dossier": relatif_a(racine, base), "entrees": entrees[:MAX_ENTREES_LISTE], "tronque": tronque}
        )

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def fs_lire_texte(fichier: str) -> str:
        """Lit le contenu d'un fichier texte (taille limitée). Pour un .xlsx, utilisez l'outil Excel.

        Args:
            fichier: Chemin du fichier, relatif au dossier de travail.
        """
        chemin = fichier_autorise(fichier)
        if chemin.suffix.lower() in EXTENSIONS_BINAIRES:
            raise ErreurOutil(f"{fichier} est un fichier binaire : utilisez l'outil Excel pour les .xlsx.")
        with verrou_fichiers(chemin), chemin.open("rb") as flux:
            donnees = flux.read(config.max_octets_lecture + 1)
        tronque = len(donnees) > config.max_octets_lecture
        texte = donnees[: config.max_octets_lecture].decode("utf-8", errors="replace")
        if tronque:
            texte += f"\n[… tronqué à {config.max_octets_lecture} octets]"
        return texte

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def fs_ecrire_texte(fichier: str, contenu: str, ecraser: bool = False) -> str:
        """Écrit un fichier texte (UTF-8). Le dossier parent doit exister.

        Args:
            fichier: Chemin du fichier, relatif au dossier de travail.
            contenu: Texte à écrire.
            ecraser: Remplacer le fichier s'il existe déjà.
        """
        chemin = fichier_autorise(fichier, doit_exister=False)
        if chemin.suffix.lower() in EXTENSIONS_BINAIRES:
            raise ErreurOutil(f"Impossible d'écrire du texte dans un fichier {chemin.suffix}.")
        if len(contenu.encode("utf-8")) > MAX_OCTETS_ECRITURE:
            raise ErreurOutil(f"Contenu trop volumineux (max {MAX_OCTETS_ECRITURE} octets).")
        with verrou_fichiers(chemin):
            if chemin.is_dir():
                raise ErreurOutil(f"{fichier} est un dossier.")
            if chemin.exists() and not ecraser:
                raise ErreurOutil(f"Le fichier existe déjà : {fichier} (ecraser=true pour le remplacer).")
            if not chemin.parent.is_dir():
                raise ErreurOutil(f"Dossier parent inexistant : {relatif_a(racine, chemin.parent)}")
            remplacer_atomiquement(chemin, lambda tmp: tmp.write_text(contenu, encoding="utf-8"))
        return f"Fichier écrit : {relatif_a(racine, chemin)} ({len(contenu)} caractères)."

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def fs_creer_dossier(dossier: str) -> str:
        """Crée un dossier (et ses parents) dans le dossier de travail.

        Args:
            dossier: Chemin du dossier, relatif au dossier de travail (ex. archives).
        """
        chemin = chemin_sur(racine, dossier)
        if chemin.is_file():
            raise ErreurOutil(f"Un fichier porte déjà ce nom : {dossier}")
        if chemin.is_dir():
            return f"Le dossier existe déjà : {relatif_a(racine, chemin)}"
        chemin.mkdir(parents=True)
        return f"Dossier créé : {relatif_a(racine, chemin)}"

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def fs_deplacer(source: str, destination: str) -> str:
        """Déplace ou renomme un fichier. Si la destination est un dossier existant, le fichier y est rangé.

        Args:
            source: Fichier à déplacer, relatif au dossier de travail.
            destination: Dossier existant ou nouveau chemin de fichier.
        """
        src = chemin_sur(racine, source)
        verifier_extension(src, config.extensions)
        dest = chemin_sur(racine, destination)
        if dest.is_dir():
            dest = dest / src.name
        verifier_extension(dest, config.extensions)
        with verrou_fichiers(src, dest):
            if not src.is_file():
                raise ErreurOutil(f"Fichier introuvable : {source}")
            if dest.exists():
                raise ErreurOutil(f"La destination existe déjà : {relatif_a(racine, dest)}")
            if not dest.parent.is_dir():
                raise ErreurOutil(
                    f"Dossier de destination inexistant : {relatif_a(racine, dest.parent)} "
                    "(créez-le avec fs_creer_dossier)"
                )
            shutil.move(str(src), str(dest))
        return f"Déplacé : {relatif_a(racine, src)} → {relatif_a(racine, dest)}"

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def fs_supprimer(fichier: str) -> str:
        """Supprime définitivement un fichier.

        Args:
            fichier: Fichier à supprimer, relatif au dossier de travail.
        """
        chemin = fichier_autorise(fichier)
        with verrou_fichiers(chemin):
            chemin.unlink()
        return f"Fichier supprimé : {relatif_a(racine, chemin)}"

    lecture = [fs_lister, fs_lire_texte]
    ecriture = [fs_ecrire_texte, fs_creer_dossier, fs_deplacer]
    for outil in lecture:
        marquer(outil, ecriture=False, validation_humaine=False)
    for outil in ecriture + [fs_supprimer]:
        marquer(outil, ecriture=True, validation_humaine=config.human_review)

    outils = lecture + (ecriture if config.allow_write else [])
    if config.allow_delete:
        outils.append(fs_supprimer)
    return outils
