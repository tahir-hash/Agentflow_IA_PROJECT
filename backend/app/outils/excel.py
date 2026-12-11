"""Tool01 — lecture et écriture de classeurs Excel avec openpyxl."""
from __future__ import annotations

import ast
import operator
from pathlib import Path
from typing import Optional, Union

from langchain_core.tools import BaseTool, tool
from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import coordinate_from_string, coordinate_to_tuple, range_boundaries
from openpyxl.utils.exceptions import CellCoordinatesException
from pydantic import BaseModel, ConfigDict, Field

from app.securite import (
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

EXTENSIONS_EXCEL = (".xlsx",)
CARACTERES_INTERDITS_FEUILLE = set('[]:*?/\\')
MAX_CELLULES_PAR_APPEL = 5000
NOTE_VALEURS = (
    "Valeurs lues en cache (data_only) : une formule jamais recalculée par Excel "
    "apparaît vide. Faites les calculs vous-même."
)


MAX_EXPRESSIONS = 2000
MAX_LONGUEUR_EXPRESSION = 1000
OPERATEURS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
UNAIRES = {ast.USub: operator.neg, ast.UAdd: operator.pos}


class Evaluateur:
    """Arithmétique exacte sur les cellules d'un classeur, sans eval : seuls nombres, + - * / et
    quelques fonctions sont acceptés."""

    def __init__(self, classeur):
        self.classeur = classeur
        self.fonctions = {
            "nombre": self.nombre,
            "cellule": self.cellule,
            "arrondi": lambda x, n=2: round(x + 0.0, int(n)),
            "somme": lambda *v: sum(v),
            "moyenne": lambda *v: sum(v) / len(v),
            "min": min,
            "max": max,
        }

    def cellule(self, feuille: str, coordonnee: str):
        return _feuille(self.classeur, feuille)[coordonnee.upper()].value

    def nombre(self, feuille: str, coordonnee: str, defaut=None):
        valeur = self.cellule(feuille, coordonnee)
        if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
            return valeur
        if defaut is not None:
            return defaut
        raise ErreurOutil(
            f"Valeur non numérique {valeur!r} en {feuille}!{coordonnee} "
            "(utilisez nombre(feuille, cellule, 0) pour la compter comme 0)"
        )

    def evaluer(self, expression: str):
        if len(expression) > MAX_LONGUEUR_EXPRESSION:
            raise ErreurOutil("Expression trop longue.")
        try:
            arbre = ast.parse(expression, mode="eval")
        except SyntaxError:
            raise ErreurOutil("Syntaxe invalide.")
        return self._noeud(arbre.body)

    def _noeud(self, noeud):
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, (int, float, str)) and not isinstance(noeud.value, bool):
            return noeud.value
        if isinstance(noeud, ast.BinOp) and type(noeud.op) in OPERATEURS:
            gauche, droite = self._noeud(noeud.left), self._noeud(noeud.right)
            if not all(isinstance(v, (int, float)) for v in (gauche, droite)):
                raise ErreurOutil("Opération sur une valeur non numérique.")
            return OPERATEURS[type(noeud.op)](gauche, droite)
        if isinstance(noeud, ast.UnaryOp) and type(noeud.op) in UNAIRES:
            return UNAIRES[type(noeud.op)](self._noeud(noeud.operand))
        if (
            isinstance(noeud, ast.Call)
            and isinstance(noeud.func, ast.Name)
            and noeud.func.id in self.fonctions
            and not noeud.keywords
        ):
            return self.fonctions[noeud.func.id](*[self._noeud(a) for a in noeud.args])
        raise ErreurOutil(f"Élément non autorisé : {ast.dump(noeud)[:60]}")


MAX_LIGNES_CALCUL = 5000


def _plage_lignes(lignes: str) -> range:
    try:
        debut, fin = (int(x) for x in lignes.split(":"))
    except ValueError:
        raise ErreurOutil(f"Lignes invalides : {lignes} (format attendu : 2:26)")
    if not 1 <= debut <= fin or fin - debut + 1 > MAX_LIGNES_CALCUL:
        raise ErreurOutil(f"Lignes invalides : {lignes} (au plus {MAX_LIGNES_CALCUL} lignes)")
    return range(debut, fin + 1)


def calculer_tableau(classeur, expressions: list[str], lignes: str, trier_par: Optional[int], rang: bool) -> list[list]:
    """Applique chaque expression modèle ({n} = numéro de ligne) à chaque ligne. Tout ou rien : la moindre
    erreur arrête le calcul, pour ne jamais produire un tableau partiellement faux."""
    if not expressions:
        raise ErreurOutil("Aucune expression.")
    if trier_par is not None and not 0 <= trier_par < len(expressions):
        raise ErreurOutil(f"trier_par doit désigner une expression (0 à {len(expressions) - 1}).")
    evaluateur = Evaluateur(classeur)
    tableau, erreurs = [], []
    for n in _plage_lignes(lignes):
        ligne = []
        for modele in expressions:
            try:
                ligne.append(evaluateur.evaluer(modele.replace("{n}", str(n))))
            except (ErreurOutil, TypeError, ValueError, ZeroDivisionError) as erreur:
                erreurs.append(f"ligne {n}, {modele[:60]} : {erreur}")
                ligne.append(None)
        tableau.append(ligne)
    if erreurs:
        raise ErreurOutil(f"{len(erreurs)} erreur(s), rien n'a été calculé. Premières : " + " | ".join(erreurs[:5]))
    if trier_par is not None:
        if not all(isinstance(l[trier_par], (int, float)) for l in tableau):
            raise ErreurOutil("La colonne de tri doit être numérique.")
        tableau.sort(key=lambda l: l[trier_par], reverse=True)
    if rang:
        cle = trier_par if trier_par is not None else 0
        precedent, rang_courant = object(), 0
        for i, ligne in enumerate(tableau, start=1):
            if ligne[cle] != precedent:
                rang_courant, precedent = i, ligne[cle]
            ligne.insert(0, rang_courant)
    return tableau


class ExcelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root: str = Field(min_length=1, description="Dossier racine du bac à sable")
    allow_write: bool = False
    human_review: bool = True
    max_lignes: int = Field(500, ge=1, le=5000)


class Cellule(BaseModel):
    cellule: str = Field(description="Coordonnée, ex. G2")
    valeur: Optional[Union[float, str]] = Field(description="Nombre, texte ou null pour vider")


class FeuilleACreer(BaseModel):
    nom: str = Field(description="Nom de la feuille")
    en_tetes: list[str] = Field(default_factory=list, description="En-têtes de la ligne 1")


def _verifier_nom_feuille(nom: str) -> None:
    if not nom or len(nom) > 31 or CARACTERES_INTERDITS_FEUILLE & set(nom):
        raise ErreurOutil(
            f"Nom de feuille invalide : {nom!r} (1 à 31 caractères, sans [ ] : * ? / \\)"
        )


def _feuille(classeur, feuille: str):
    if feuille not in classeur.sheetnames:
        raise ErreurOutil(
            f"Feuille inconnue : {feuille}. Feuilles disponibles : {', '.join(classeur.sheetnames)}"
        )
    return classeur[feuille]


def fabrique_excel(config: ExcelConfig) -> list[BaseTool]:
    racine = Path(config.root).resolve()

    def chemin_excel(fichier: str, *, doit_exister: bool = True) -> Path:
        chemin = chemin_sur(racine, fichier)
        verifier_extension(chemin, EXTENSIONS_EXCEL)
        if doit_exister and not chemin.is_file():
            raise ErreurOutil(f"Fichier introuvable : {fichier}")
        return chemin

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def excel_lister_feuilles(fichier: str) -> str:
        """Liste les feuilles d'un classeur Excel avec leurs dimensions.

        Args:
            fichier: Chemin du classeur, relatif au dossier de travail (ex. notes_M2GL.xlsx).
        """
        chemin = chemin_excel(fichier)
        with verrou_fichiers(chemin):
            classeur = load_workbook(chemin, data_only=True)
        try:
            feuilles = [
                {
                    "nom": f.title,
                    "dimensions": f.dimensions,
                    "lignes": f.max_row,
                    "colonnes": f.max_column,
                }
                for f in classeur.worksheets
            ]
        finally:
            classeur.close()
        return en_json({"fichier": relatif_a(racine, chemin), "feuilles": feuilles})

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def excel_lire_plage(fichier: str, feuille: str, plage: Optional[str] = None) -> str:
        """Lit une plage de cellules d'une feuille Excel. Les formules sont lues en valeurs cache.

        Args:
            fichier: Chemin du classeur, relatif au dossier de travail.
            feuille: Nom exact de la feuille.
            plage: Plage au format A1:F40. Omise, toute la zone utilisée est lue.
        """
        chemin = chemin_excel(fichier)
        bornes: dict = {}
        if plage:
            try:
                min_col, min_row, max_col, max_row = range_boundaries(plage.upper())
            except (ValueError, CellCoordinatesException):
                raise ErreurOutil(f"Plage invalide : {plage} (exemple attendu : A1:F40)")
            bornes = dict(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col)

        with verrou_fichiers(chemin):
            classeur = load_workbook(chemin, data_only=True, read_only=True)
            try:
                lignes, tronque = [], False
                for ligne in _feuille(classeur, feuille).iter_rows(values_only=True, **bornes):
                    if len(lignes) == config.max_lignes:
                        tronque = True
                        break
                    lignes.append(list(ligne))
            finally:
                classeur.close()

        while lignes and all(v is None for v in lignes[-1]):
            lignes.pop()
        return en_json(
            {
                "feuille": feuille,
                "plage": plage or "zone utilisée",
                "lignes": lignes,
                "nb_lignes": len(lignes),
                "tronque": tronque,
                "remarque": NOTE_VALEURS
                + (f" Résultat limité à {config.max_lignes} lignes : lisez la suite par plage." if tronque else ""),
            }
        )

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def excel_calculer(
        fichier: str,
        expressions: list[str],
        lignes: Optional[str] = None,
        trier_par: Optional[int] = None,
    ) -> str:
        """Calcule exactement des expressions arithmétiques sur les cellules d'un classeur. Ne calcule jamais de tête : utilise cet outil.

        Fonctions : nombre(feuille, cellule, defaut) lit une valeur numérique (defaut remplace un texte comme ABS),
        cellule(feuille, cellule), arrondi(x, n), somme(...), moyenne(...), min(...), max(...). Opérateurs : + - * /.
        Exemple : "arrondi(0.4*nombre('Agents IA','D2',0) + 0.6*nombre('Agents IA','E2',0), 2)".

        Args:
            fichier: Chemin du classeur, relatif au dossier de travail.
            expressions: Expressions à calculer. Avec lignes, ce sont des modèles où {n} est le numéro de ligne.
            lignes: Optionnel, ex. 2:26 : applique chaque modèle à chaque ligne et renvoie un tableau.
            trier_par: Optionnel, avec lignes : indice de l'expression servant au tri décroissant.
        """
        if lignes:
            chemin = chemin_excel(fichier)
            with verrou_fichiers(chemin):
                classeur = load_workbook(chemin, data_only=True)
            try:
                tableau = calculer_tableau(classeur, expressions, lignes, trier_par, rang=False)
            finally:
                classeur.close()
            return en_json({"lignes": tableau, "remarque": NOTE_VALEURS})
        if not expressions:
            raise ErreurOutil("Aucune expression.")
        if len(expressions) > MAX_EXPRESSIONS:
            raise ErreurOutil(f"Trop d'expressions en un appel (max {MAX_EXPRESSIONS}).")
        chemin = chemin_excel(fichier)
        with verrou_fichiers(chemin):
            classeur = load_workbook(chemin, data_only=True)
        try:
            evaluateur = Evaluateur(classeur)
            resultats = []
            for expression in expressions:
                try:
                    resultats.append({"expression": expression, "valeur": evaluateur.evaluer(expression)})
                except ErreurOutil as erreur:
                    resultats.append({"expression": expression, "erreur": str(erreur)})
                except (TypeError, ValueError, ZeroDivisionError) as erreur:
                    resultats.append({"expression": expression, "erreur": f"{type(erreur).__name__} : {erreur}"})
        finally:
            classeur.close()
        return en_json({"resultats": resultats, "remarque": NOTE_VALEURS})

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def excel_ecrire_calcul(
        fichier_source: str,
        fichier: str,
        feuille: str,
        cellule_depart: str,
        en_tetes: list[str],
        expressions: list[str],
        lignes: str,
        trier_par: Optional[int] = None,
        rang: bool = False,
    ) -> str:
        """Calcule un tableau en Python à partir d'un classeur source et l'écrit directement : aucune valeur n'est recopiée à la main.

        Chaque expression est un modèle où {n} est le numéro de ligne du classeur source (mêmes fonctions qu'excel_calculer).
        Exemple, colonne Moyenne : fichier_source=fichier="notes.xlsx", feuille="Agents IA", cellule_depart="F1",
        en_tetes=["Moyenne"], expressions=["arrondi(0.4*nombre('Agents IA','D{n}',0)+0.6*nombre('Agents IA','E{n}',0),2)"], lignes="2:26".

        Args:
            fichier_source: Classeur où sont lues les cellules des expressions.
            fichier: Classeur de destination (doit exister ; peut être le même que la source).
            feuille: Feuille de destination (doit exister).
            cellule_depart: Coin haut gauche du tableau écrit (les en-têtes), ex. A1.
            en_tetes: En-têtes, un par colonne écrite (rang compris s'il est demandé).
            expressions: Une expression modèle par colonne calculée.
            lignes: Lignes du classeur source à parcourir, ex. 2:26.
            trier_par: Optionnel : indice de l'expression servant au tri décroissant.
            rang: Ajoute une première colonne Rang (ex aequo au même rang).
        """
        try:
            ligne0, colonne0 = coordinate_to_tuple(cellule_depart.upper())
        except (ValueError, CellCoordinatesException):
            raise ErreurOutil(f"Coordonnée invalide : {cellule_depart} (ex. A1)")
        nb_colonnes = len(expressions) + (1 if rang else 0)
        if len(en_tetes) != nb_colonnes:
            raise ErreurOutil(f"{nb_colonnes} en-tête(s) attendu(s), {len(en_tetes)} fourni(s).")

        source = chemin_excel(fichier_source)
        destination = chemin_excel(fichier)
        with verrou_fichiers(source, destination):
            classeur_source = load_workbook(source, data_only=True)
            try:
                tableau = calculer_tableau(classeur_source, expressions, lignes, trier_par, rang)
            finally:
                classeur_source.close()
            classeur = load_workbook(destination)
            onglet = _feuille(classeur, feuille)
            for j, valeur in enumerate([en_tetes, *tableau]):
                for k, cellule in enumerate(valeur):
                    onglet.cell(row=ligne0 + j, column=colonne0 + k, value=cellule)
            remplacer_atomiquement(destination, classeur.save)
        return (
            f"{len(tableau)} ligne(s) × {nb_colonnes} colonne(s) calculées et écrites dans "
            f"{relatif_a(racine, destination)} / {feuille} à partir de {cellule_depart.upper()}."
        )

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def excel_ecrire_cellules(fichier: str, feuille: str, cellules: list[Cellule]) -> str:
        """Écrit des valeurs dans des cellules d'une feuille existante (les formules existantes sont conservées ailleurs).

        Args:
            fichier: Chemin du classeur, relatif au dossier de travail.
            feuille: Nom exact de la feuille.
            cellules: Liste de cellules à écrire, ex. [{"cellule": "G2", "valeur": 14.5}].
        """
        if not cellules:
            raise ErreurOutil("Aucune cellule à écrire.")
        if len(cellules) > MAX_CELLULES_PAR_APPEL:
            raise ErreurOutil(f"Trop de cellules en un appel (max {MAX_CELLULES_PAR_APPEL}).")
        cellules = [Cellule.model_validate(c) for c in cellules]
        for c in cellules:
            try:
                coordinate_from_string(c.cellule.upper())
            except (ValueError, CellCoordinatesException):
                raise ErreurOutil(f"Coordonnée invalide : {c.cellule} (ex. G2)")

        chemin = chemin_excel(fichier)
        with verrou_fichiers(chemin):
            classeur = load_workbook(chemin)  # data_only=False : on ne détruit pas les formules
            onglet = _feuille(classeur, feuille)
            for c in cellules:
                onglet[c.cellule.upper()] = c.valeur
            remplacer_atomiquement(chemin, classeur.save)
        return f"{len(cellules)} cellule(s) écrite(s) dans {relatif_a(racine, chemin)} / {feuille}."

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def excel_ajouter_feuille(fichier: str, nom: str, en_tetes: list[str]) -> str:
        """Ajoute une nouvelle feuille, avec ses en-têtes en ligne 1, à un classeur existant.

        Args:
            fichier: Chemin du classeur, relatif au dossier de travail.
            nom: Nom de la nouvelle feuille.
            en_tetes: En-têtes de colonnes, ex. ["Rang", "Nom", "Moyenne"].
        """
        _verifier_nom_feuille(nom)
        chemin = chemin_excel(fichier)
        with verrou_fichiers(chemin):
            classeur = load_workbook(chemin)
            if nom in classeur.sheetnames:
                raise ErreurOutil(f"La feuille {nom} existe déjà dans {fichier}.")
            onglet = classeur.create_sheet(nom)
            if en_tetes:
                onglet.append(list(en_tetes))
            remplacer_atomiquement(chemin, classeur.save)
        return f"Feuille {nom} ajoutée à {relatif_a(racine, chemin)}."

    @tool(parse_docstring=True)
    @erreurs_en_texte
    def excel_creer_classeur(fichier: str, feuilles: list[FeuilleACreer], ecraser: bool = False) -> str:
        """Crée un nouveau classeur Excel avec des feuilles et leurs en-têtes.

        Args:
            fichier: Chemin du nouveau classeur, relatif au dossier de travail (ex. resultats.xlsx).
            feuilles: Feuilles à créer, ex. [{"nom": "Classement", "en_tetes": ["Rang", "Nom"]}].
            ecraser: Remplacer le fichier s'il existe déjà.
        """
        feuilles = [FeuilleACreer.model_validate(f) for f in feuilles]
        if not feuilles:
            raise ErreurOutil("Indiquez au moins une feuille.")
        noms = [f.nom for f in feuilles]
        for nom in noms:
            _verifier_nom_feuille(nom)
        if len(set(noms)) != len(noms):
            raise ErreurOutil("Deux feuilles portent le même nom.")

        chemin = chemin_excel(fichier, doit_exister=False)
        classeur = Workbook()
        classeur.remove(classeur.active)
        for f in feuilles:
            onglet = classeur.create_sheet(f.nom)
            if f.en_tetes:
                onglet.append(f.en_tetes)

        with verrou_fichiers(chemin):
            if chemin.exists() and not ecraser:
                raise ErreurOutil(f"Le fichier existe déjà : {fichier} (ecraser=true pour le remplacer).")
            if not chemin.parent.is_dir():
                raise ErreurOutil(f"Dossier parent inexistant : {relatif_a(racine, chemin.parent)}")
            remplacer_atomiquement(chemin, classeur.save)
        return f"Classeur créé : {relatif_a(racine, chemin)} (feuilles : {', '.join(noms)})."

    lecture = [excel_lister_feuilles, excel_lire_plage, excel_calculer]
    ecriture = [excel_ecrire_calcul, excel_ecrire_cellules, excel_ajouter_feuille, excel_creer_classeur]
    for outil in lecture:
        marquer(outil, ecriture=False, validation_humaine=False)
    for outil in ecriture:
        marquer(outil, ecriture=True, validation_humaine=config.human_review)
    return lecture + (ecriture if config.allow_write else [])
