"""Ce qu'une exécution a produit : les fichiers écrits, et leur aperçu en lecture seule."""
from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from app.securite import AccesRefuse, ErreurOutil, chemin_sur, verrou_fichiers
from app.workflow import Workflow, resoudre_racine

ECRITURES_PAR_FICHIER = {
    "excel_ecrire_calcul",
    "excel_ecrire_cellules",
    "excel_ajouter_feuille",
    "excel_creer_classeur",
    "fs_ecrire_texte",
}
EXTENSIONS_TEXTE = {".txt", ".csv", ".md", ".json"}
MAX_LIGNES_APERCU = 200
MAX_COLONNES_APERCU = 30
MAX_OCTETS_APERCU = 50_000


class FormatNonPrisEnCharge(ValueError):
    pass


def _reussi(resultat: dict) -> bool:
    texte = resultat.get("resultat", "")
    return resultat.get("statut") != "error" and not texte.startswith(("Erreur", "Refusé", "Action refusée"))


def fichiers_produits(wf: Workflow, evenements: list[dict], base_dir: Path) -> list[str]:
    """Les fichiers qu'une exécution a écrits ou déplacés et qui existent encore, relatifs à base_dir.
    Chaque chemin est résolu avec la racine du bloc qui a fait l'écriture, comme l'outil l'a fait."""
    blocs = {n.id: n for n in wf.nodes}
    reussis = {e["id"] for e in evenements if e.get("type") == "tool_result" and _reussi(e)}
    chemins: list[str] = []
    for e in evenements:
        if e.get("type") != "tool_call" or e["id"] not in reussis or e.get("bloc") not in blocs:
            continue
        args = e.get("arguments") or {}
        try:
            racine = resoudre_racine(base_dir, blocs[e["bloc"]].data.root)
            if e["outil"] in ECRITURES_PAR_FICHIER:
                chemin = chemin_sur(racine, args["fichier"])
            elif e["outil"] == "fs_deplacer":
                chemin = chemin_sur(racine, args["destination"])
                if chemin.is_dir():
                    chemin = chemin / Path(args["source"]).name
            else:
                continue
        except (AccesRefuse, KeyError, TypeError):
            continue
        if chemin.is_file():
            relatif = chemin.relative_to(base_dir.resolve()).as_posix()
            if relatif not in chemins:
                chemins.append(relatif)
    return chemins


def _valeur(v: Any) -> Any:
    if isinstance(v, (datetime, date, time)):
        return v.isoformat()
    return v


def apercu(base_dir: Path, relatif: str) -> dict:
    """Aperçu en lecture seule d'un fichier du dossier de travail (jamais en dehors)."""
    chemin = resoudre_racine(base_dir, relatif)
    if not chemin.is_file():
        raise ErreurOutil(f"Fichier introuvable : {relatif}")
    extension = chemin.suffix.lower()
    if extension == ".xlsx":
        with verrou_fichiers(chemin):
            classeur = load_workbook(chemin, data_only=True, read_only=True)
            try:
                feuilles = []
                for onglet in classeur.worksheets:
                    lignes, tronque = [], False
                    for ligne in onglet.iter_rows(values_only=True, max_col=MAX_COLONNES_APERCU):
                        if len(lignes) == MAX_LIGNES_APERCU:
                            tronque = True
                            break
                        lignes.append([_valeur(v) for v in ligne])
                    while lignes and all(v is None for v in lignes[-1]):
                        lignes.pop()
                    largeur = max((i + 1 for l in lignes for i, v in enumerate(l) if v is not None), default=0)
                    lignes = [l[:largeur] for l in lignes]
                    feuilles.append({"nom": onglet.title, "lignes": lignes, "tronque": tronque})
            finally:
                classeur.close()
        return {"chemin": relatif, "type": "excel", "feuilles": feuilles}
    if extension in EXTENSIONS_TEXTE:
        with verrou_fichiers(chemin), chemin.open("rb") as flux:
            donnees = flux.read(MAX_OCTETS_APERCU + 1)
        return {
            "chemin": relatif,
            "type": "texte",
            "texte": donnees[:MAX_OCTETS_APERCU].decode("utf-8", errors="replace"),
            "tronque": len(donnees) > MAX_OCTETS_APERCU,
        }
    raise FormatNonPrisEnCharge(f"Pas d'aperçu pour les fichiers {extension or 'sans extension'}.")
