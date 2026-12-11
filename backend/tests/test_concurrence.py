from concurrent.futures import ThreadPoolExecutor

from openpyxl import load_workbook

from app.outils import ExcelConfig, FsConfig, fabrique_excel, fabrique_fs
from tests.conftest import par_nom


def test_ecritures_paralleles_sur_le_meme_classeur(espace):
    """ToolNode exécute en parallèle les appels d'un même tour : le classeur ne doit pas être corrompu."""
    ecrire = par_nom(fabrique_excel(ExcelConfig(root=str(espace / "data"), allow_write=True)))["excel_ecrire_cellules"]
    feuilles = ["Agents IA", "Génie logiciel avancé", "Architecture logicielle",
                "Bases de données avancées", "Gestion de projet"]

    def ecrire_feuille(feuille):
        return ecrire.invoke({"fichier": "notes_M2GL.xlsx", "feuille": feuille,
                              "cellules": [{"cellule": "F1", "valeur": "Moyenne"},
                                           {"cellule": "F2", "valeur": len(feuille)}]})

    with ThreadPoolExecutor(max_workers=5) as pool:
        resultats = list(pool.map(ecrire_feuille, feuilles * 3))

    assert all(r.startswith("2 cellule(s)") for r in resultats), resultats
    classeur = load_workbook(espace / "data" / "notes_M2GL.xlsx")
    for feuille in feuilles:
        assert classeur[feuille]["F1"].value == "Moyenne"
        assert classeur[feuille]["F2"].value == len(feuille)
    assert not list((espace / "data").glob(".*.tmp"))


def test_deplacement_pendant_ecriture(espace):
    excel = par_nom(fabrique_excel(ExcelConfig(root=str(espace / "data"), allow_write=True)))
    fs = par_nom(fabrique_fs(FsConfig(root=str(espace), allow_write=True)))
    (espace / "archives").mkdir()

    def ecrire():
        return excel["excel_ecrire_cellules"].invoke(
            {"fichier": "notes_M2GL.xlsx", "feuille": "Agents IA", "cellules": [{"cellule": "F2", "valeur": 1}]})

    def deplacer():
        return fs["fs_deplacer"].invoke({"source": "data/notes_M2GL.xlsx", "destination": "archives"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda f: f(), [ecrire, deplacer]))

    restant = list(espace.rglob("notes_M2GL.xlsx"))
    assert len(restant) == 1
    load_workbook(restant[0])  # lisible, pas corrompu
