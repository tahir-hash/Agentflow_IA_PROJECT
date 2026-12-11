import json

from openpyxl import load_workbook

from app.outils import ExcelConfig, fabrique_excel
from tests.conftest import par_nom


def outils(espace, **options):
    return par_nom(fabrique_excel(ExcelConfig(root=str(espace / "data"), **options)))


def test_lecture_seule_par_defaut(espace):
    assert set(outils(espace)) == {"excel_lister_feuilles", "excel_lire_plage", "excel_calculer"}


def test_lister_feuilles(espace):
    resultat = json.loads(outils(espace)["excel_lister_feuilles"].invoke({"fichier": "notes_M2GL.xlsx"}))
    noms = [f["nom"] for f in resultat["feuilles"]]
    assert noms[0] == "Infos" and "Agents IA" in noms and len(noms) == 6


def test_lire_plage_et_abs(espace):
    resultat = json.loads(
        outils(espace)["excel_lire_plage"].invoke(
            {"fichier": "notes_M2GL.xlsx", "feuille": "Agents IA", "plage": "A1:E26"}
        )
    )
    assert resultat["lignes"][0] == ["Matricule", "Prénom", "Nom", "CC (/20)", "Examen (/20)"]
    assert resultat["lignes"][1][:3] == ["ISI-M2GL-001", "Awa", "Diop"]
    assert "cache" in resultat["remarque"]


def test_lecture_limitee(espace):
    outil = outils(espace, max_lignes=5)["excel_lire_plage"]
    resultat = json.loads(outil.invoke({"fichier": "notes_M2GL.xlsx", "feuille": "Agents IA"}))
    assert resultat["nb_lignes"] == 5 and resultat["tronque"] is True


def test_erreurs_lisibles(espace):
    lire = outils(espace)["excel_lire_plage"]
    assert lire.invoke({"fichier": "notes_M2GL.xlsx", "feuille": "Maths2"}).startswith(
        "Erreur : Feuille inconnue : Maths2"
    )
    assert "Plage invalide" in lire.invoke({"fichier": "notes_M2GL.xlsx", "feuille": "Infos", "plage": "A1-F40"})
    assert lire.invoke({"fichier": "absent.xlsx", "feuille": "x"}) == "Erreur : Fichier introuvable : absent.xlsx"
    assert lire.invoke({"fichier": "../../etc/passwd.xlsx", "feuille": "x"}).startswith("Refusé")
    assert lire.invoke({"fichier": "lisezmoi.txt", "feuille": "x"}).startswith("Refusé")


def test_ecrire_cellules(espace):
    ecrire = outils(espace, allow_write=True)["excel_ecrire_cellules"]
    message = ecrire.invoke(
        {
            "fichier": "notes_M2GL.xlsx",
            "feuille": "Agents IA",
            "cellules": [{"cellule": "F1", "valeur": "Moyenne"}, {"cellule": "f2", "valeur": 13.9}],
        }
    )
    assert message.startswith("2 cellule(s)")
    feuille = load_workbook(espace / "data" / "notes_M2GL.xlsx")["Agents IA"]
    assert feuille["F1"].value == "Moyenne" and feuille["F2"].value == 13.9
    assert "Coordonnée invalide" in ecrire.invoke(
        {"fichier": "notes_M2GL.xlsx", "feuille": "Agents IA", "cellules": [{"cellule": "2G", "valeur": 1}]}
    )


def test_creer_classeur_et_ajouter_feuille(espace):
    o = outils(espace, allow_write=True)
    message = o["excel_creer_classeur"].invoke(
        {"fichier": "resultats.xlsx", "feuilles": [{"nom": "Classement", "en_tetes": ["Rang", "Nom", "Moyenne"]}]}
    )
    assert message.startswith("Classeur créé : resultats.xlsx")
    assert "existe déjà" in o["excel_creer_classeur"].invoke(
        {"fichier": "resultats.xlsx", "feuilles": [{"nom": "X"}]}
    )
    assert "ajoutée" in o["excel_ajouter_feuille"].invoke(
        {"fichier": "resultats.xlsx", "nom": "Stats", "en_tetes": ["Indicateur", "Valeur"]}
    )
    assert "Nom de feuille invalide" in o["excel_ajouter_feuille"].invoke(
        {"fichier": "resultats.xlsx", "nom": "a/b", "en_tetes": []}
    )
    classeur = load_workbook(espace / "data" / "resultats.xlsx")
    assert classeur.sheetnames == ["Classement", "Stats"]
    assert [c.value for c in classeur["Classement"][1]] == ["Rang", "Nom", "Moyenne"]


def test_metadonnees_ecriture(espace):
    o = outils(espace, allow_write=True, human_review=True)
    assert o["excel_ecrire_cellules"].metadata == {"ecriture": True, "validation_humaine": True}
    assert o["excel_lire_plage"].metadata["validation_humaine"] is False


def test_calculer_exact_et_abs(espace):
    calculer = outils(espace)["excel_calculer"]
    resultats = json.loads(calculer.invoke({"fichier": "notes_M2GL.xlsx", "expressions": [
        "arrondi(0.4*nombre('Agents IA','D2') + 0.6*nombre('Agents IA','E2'), 2)",
        "somme(1, 2, 3) / 3",
        "nombre('Infos','B5')",
    ]}))["resultats"]
    assert [r["valeur"] for r in resultats] == [13.9, 2.0, 3]


def test_calculer_abs_et_erreurs(espace):
    from openpyxl import load_workbook as charger
    feuille = charger(espace / "data" / "notes_M2GL.xlsx")
    abs_ = next((f.title, c.coordinate) for f in feuille.worksheets[1:] for l in f.iter_rows() for c in l if c.value == "ABS")
    calculer = outils(espace)["excel_calculer"]
    r = json.loads(calculer.invoke({"fichier": "notes_M2GL.xlsx", "expressions": [
        f"nombre('{abs_[0]}','{abs_[1]}')",
        f"nombre('{abs_[0]}','{abs_[1]}', 0)",
        "__import__('os').system('x')",
        "2**999999",
        "1/0",
        "nombre('Maths2','A1')",
    ]}))["resultats"]
    assert "ABS" in r[0]["erreur"] and r[1]["valeur"] == 0
    assert all("erreur" in x for x in r[2:])
    assert "Feuille inconnue" in r[5]["erreur"]


MATIERES = {"Agents IA": 3, "Génie logiciel avancé": 3, "Architecture logicielle": 2,
            "Bases de données avancées": 2, "Gestion de projet": 1}


def attendu(chemin):
    """Calcul de référence, indépendant de l'outil."""
    from openpyxl import load_workbook as charger
    classeur = charger(chemin, data_only=True)
    total, noms = {}, {}
    for feuille, coef in MATIERES.items():
        for l in classeur[feuille].iter_rows(min_row=2, values_only=True):
            note = lambda v: 0 if v == "ABS" else v
            total[l[0]] = total.get(l[0], 0) + coef * round(0.4 * note(l[3]) + 0.6 * note(l[4]), 2)
            noms[l[0]] = (l[1], l[2])
    return {m: (noms[m], round(t / sum(MATIERES.values()), 2)) for m, t in total.items()}


def test_scenario_complet_sans_recopie(espace):
    reference = attendu(espace / "data" / "notes_M2GL.xlsx")
    o = outils(espace, allow_write=True)
    for feuille in MATIERES:
        message = o["excel_ecrire_calcul"].invoke({
            "fichier_source": "notes_M2GL.xlsx", "fichier": "notes_M2GL.xlsx", "feuille": feuille,
            "cellule_depart": "F1", "en_tetes": ["Moyenne"], "lignes": "2:26",
            "expressions": [f"arrondi(0.4*nombre('{feuille}','D{{n}}',0)+0.6*nombre('{feuille}','E{{n}}',0),2)"]})
        assert message.startswith("25 ligne(s)"), message
    o["excel_creer_classeur"].invoke({"fichier": "resultats.xlsx", "feuilles": [{"nom": "Classement"}]})
    generale = "arrondi((" + "+".join(f"{c}*nombre('{f}','F{{n}}')" for f, c in MATIERES.items()) + ")/11,2)"
    message = o["excel_ecrire_calcul"].invoke({
        "fichier_source": "notes_M2GL.xlsx", "fichier": "resultats.xlsx", "feuille": "Classement",
        "cellule_depart": "A1", "en_tetes": ["Rang", "Matricule", "Prénom", "Nom", "Moyenne générale"],
        "expressions": ["cellule('Agents IA','A{n}')", "cellule('Agents IA','B{n}')",
                        "cellule('Agents IA','C{n}')", generale],
        "lignes": "2:26", "trier_par": 3, "rang": True})
    assert message.startswith("25 ligne(s) × 5"), message

    lignes = list(load_workbook(espace / "data" / "resultats.xlsx")["Classement"].iter_rows(min_row=2, values_only=True))
    assert len(lignes) == 25 and {l[1] for l in lignes} == set(reference)
    for rang, matricule, prenom, nom, moyenne in lignes:
        assert ((prenom, nom), moyenne) == reference[matricule]
    assert [l[4] for l in lignes] == sorted((l[4] for l in lignes), reverse=True)
    assert lignes[0][:2] == (1, "ISI-M2GL-025") and lignes[0][4] == 16.59


def test_ecrire_calcul_tout_ou_rien(espace):
    from openpyxl import load_workbook as charger
    feuille, colonne = next((f.title, c.column_letter) for f in charger(espace / "data" / "notes_M2GL.xlsx").worksheets[1:]
                            for l in f.iter_rows() for c in l if c.value == "ABS")
    o = outils(espace, allow_write=True)
    avant = (espace / "data" / "notes_M2GL.xlsx").read_bytes()
    message = o["excel_ecrire_calcul"].invoke({
        "fichier_source": "notes_M2GL.xlsx", "fichier": "notes_M2GL.xlsx", "feuille": feuille,
        "cellule_depart": "F1", "en_tetes": ["X"], "lignes": "2:26",
        "expressions": [f"nombre('{feuille}','{colonne}{{n}}')"]})  # ABS sans valeur par défaut
    assert "rien n'a été calculé" in message and "ABS" in message
    assert (espace / "data" / "notes_M2GL.xlsx").read_bytes() == avant
    assert "en-tête" in o["excel_ecrire_calcul"].invoke({
        "fichier_source": "notes_M2GL.xlsx", "fichier": "notes_M2GL.xlsx", "feuille": "Agents IA",
        "cellule_depart": "F1", "en_tetes": [], "lignes": "2:26", "expressions": ["1"]})


def test_calculer_par_ligne_trie(espace):
    r = json.loads(outils(espace)["excel_calculer"].invoke({
        "fichier": "notes_M2GL.xlsx", "lignes": "2:4", "trier_par": 1,
        "expressions": ["cellule('Agents IA','A{n}')", "nombre('Agents IA','E{n}',0)"]}))
    assert [l[1] for l in r["lignes"]] == sorted((l[1] for l in r["lignes"]), reverse=True) and len(r["lignes"]) == 3
