"""Le scénario imposé, rejoué de bout en bout avec un modèle simulé (sans réseau)."""
import copy

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from openpyxl import load_workbook

from app.compilateur import compiler
from app.modeles import ModeleScripte
from app.moteur import config_execution, entree_decision, entree_message, executer_tout
from app.workflow import Workflow, WorkflowInvalide
from tests.test_workflow import WF_NOTES, bloc


def appel(nom, args, id_):
    return {"name": nom, "args": args, "id": id_, "type": "tool_call"}


def scenario() -> list[AIMessage]:
    return [
        AIMessage("", tool_calls=[appel("excel_lister_feuilles", {"fichier": "notes_M2GL.xlsx"}, "c1")]),
        AIMessage("", tool_calls=[appel("excel_lire_plage", {"fichier": "notes_M2GL.xlsx", "feuille": "Agents IA", "plage": "A1:E3"}, "c2")]),
        AIMessage("J'écris les moyennes.", tool_calls=[
            appel("excel_ecrire_cellules", {"fichier": "notes_M2GL.xlsx", "feuille": "Agents IA",
                                            "cellules": [{"cellule": "F1", "valeur": "Moyenne"},
                                                         {"cellule": "F2", "valeur": 13.9}]}, "c3"),
            appel("excel_creer_classeur", {"fichier": "resultats.xlsx",
                                           "feuilles": [{"nom": "Classement", "en_tetes": ["Rang", "Nom"]}]}, "c4"),
        ]),
        AIMessage("", tool_calls=[appel("fs_creer_dossier", {"dossier": "archives"}, "c5")]),
        AIMessage("", tool_calls=[appel("fs_deplacer", {"source": "lisezmoi.txt", "destination": "archives"}, "c6")]),
        AIMessage("Résumé : resultats.xlsx créé, colonne Moyenne ajoutée, archives créé ; déplacement refusé."),
    ]


def preparer(espace, reponses, **modifs_agent):
    donnees = copy.deepcopy(WF_NOTES)
    bloc(donnees, "agent")["data"].update(modifs_agent)
    journal = []
    modele = ModeleScripte(reponses=reponses)
    agent = compiler(
        Workflow.model_validate(donnees),
        InMemorySaver(),
        base_dir=espace.parent,
        fabrique_modele=lambda _: modele,
        journal=journal.append,
    )
    return agent, modele, journal


def test_scenario_avec_validations(espace):
    agent, modele, journal = preparer(espace, scenario())
    config = config_execution(agent, thread_id="t1", run_id="r1")

    r = executer_tout(agent, entree_message("Calcule la moyenne…"), config)
    assert r.statut == "en_attente" and r.en_attente["outil"] == "excel_ecrire_cellules"
    assert r.en_attente["bloc"] == "excel"
    assert [e["type"] for e in r.evenements if e["type"] in ("tool_call", "tool_result")][:4] == [
        "tool_call", "tool_result", "tool_call", "tool_result"]

    # Deux écritures dans le même tour → deux validations successives.
    r = executer_tout(agent, entree_decision(True), config)
    assert r.en_attente["outil"] == "excel_creer_classeur"
    assert not (espace / "data" / "resultats.xlsx").exists()  # rien d'écrit avant la 2e validation
    r = executer_tout(agent, entree_decision(True), config)
    assert r.en_attente["outil"] == "fs_creer_dossier"
    r = executer_tout(agent, entree_decision(True), config)
    assert r.en_attente["outil"] == "fs_deplacer"
    r = executer_tout(agent, entree_decision(False, "pas maintenant"), config)

    assert r.statut == "termine" and r.reponse.startswith("Résumé")
    assert load_workbook(espace / "data" / "notes_M2GL.xlsx")["Agents IA"]["F2"].value == 13.9
    assert (espace / "data" / "resultats.xlsx").is_file()
    assert (espace / "archives").is_dir() and (espace / "lisezmoi.txt").is_file()

    refus = [m for m in modele.appels[-1] if isinstance(m, ToolMessage) and m.tool_call_id == "c6"][0]
    assert "refusée" in refus.content and "pas maintenant" in refus.content
    assert [(j["fonction"], j["statut"]) for j in journal][-1] == ("fs_deplacer", "refuse")
    assert all(j["run_id"] == "r1" and j["workflow_id"] == "wf-notes" for j in journal)
    assert set(modele.outils_lies) >= {"excel_ecrire_cellules", "fs_deplacer"}


def test_sans_validation_humaine(espace):
    donnees_reponses = [
        AIMessage("", tool_calls=[appel("fs_creer_dossier", {"dossier": "archives"}, "c1")]),
        AIMessage("Fait."),
    ]
    donnees = copy.deepcopy(WF_NOTES)
    bloc(donnees, "fs")["data"]["human_review"] = False
    modele = ModeleScripte(reponses=donnees_reponses)
    agent = compiler(Workflow.model_validate(donnees), InMemorySaver(), base_dir=espace.parent,
                     fabrique_modele=lambda _: modele, journal=lambda _: None)
    r = executer_tout(agent, entree_message("go"), config_execution(agent, "t", "r"))
    assert r.statut == "termine" and (espace / "archives").is_dir()


def test_erreur_outil_ne_stoppe_pas_l_agent(espace):
    reponses = [
        AIMessage("", tool_calls=[appel("excel_lire_plage", {"fichier": "notes_M2GL.xlsx", "feuille": "Maths2"}, "c1")]),
        AIMessage("La feuille Maths2 n'existe pas."),
    ]
    agent, modele, journal = preparer(espace, reponses)
    r = executer_tout(agent, entree_message("lis Maths2"), config_execution(agent, "t", "r"))
    assert r.statut == "termine"
    resultat = [e for e in r.evenements if e["type"] == "tool_result"][0]
    assert resultat["resultat"].startswith("Erreur : Feuille inconnue : Maths2")
    assert journal[0]["statut"] == "erreur"


def test_max_iterations(espace):
    boucle = [AIMessage("", tool_calls=[appel("fs_lister", {}, f"c{i}")]) for i in range(5)]
    agent, _, _ = preparer(espace, boucle, max_iterations=2)
    r = executer_tout(agent, entree_message("boucle"), config_execution(agent, "t", "r"))
    assert r.statut == "termine" and "itérations (2)" in r.reponse


def test_memoire_entre_deux_messages(espace):
    agent, modele, _ = preparer(espace, [AIMessage("Bonjour Tahir."), AIMessage("Tu t'appelles Tahir.")])
    executer_tout(agent, entree_message("Je suis Tahir"), config_execution(agent, "conv", "r1"))
    executer_tout(agent, entree_message("Qui suis-je ?"), config_execution(agent, "conv", "r2"))
    contenus = [m.content for m in modele.appels[-1]]
    assert "Je suis Tahir" in contenus and "Bonjour Tahir." in contenus


def test_outil_debranche_absent_du_modele(espace):
    donnees = copy.deepcopy(WF_NOTES)
    donnees["nodes"] = [n for n in donnees["nodes"] if n["id"] != "fs"]
    donnees["edges"] = [e for e in donnees["edges"] if e["source"] != "fs"]
    modele = ModeleScripte(reponses=[])
    compiler(Workflow.model_validate(donnees), InMemorySaver(), base_dir=espace.parent,
             fabrique_modele=lambda _: modele)
    assert modele.outils_lies and not any(n.startswith("fs_") for n in modele.outils_lies)


def test_workflow_invalide_refuse_a_la_compilation(espace):
    donnees = copy.deepcopy(WF_NOTES)
    bloc(donnees, "agent")["data"]["model"] = ""
    with pytest.raises(WorkflowInvalide, match="Agent sans modèle"):
        compiler(Workflow.model_validate(donnees), InMemorySaver(), base_dir=espace.parent)


class ModeleSurcharge(ModeleScripte):
    echecs: int = 1

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.echecs:
            self.echecs -= 1
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return super()._generate(messages, stop, run_manager, **kwargs)


def test_reessai_si_fournisseur_surcharge(espace):
    modele = ModeleSurcharge(reponses=[AIMessage("Réponse après surcharge.")])
    agent = compiler(Workflow.model_validate(WF_NOTES), InMemorySaver(), base_dir=espace.parent,
                     fabrique_modele=lambda _: modele)
    r = executer_tout(agent, entree_message("bonjour"), config_execution(agent, "t", "r"))
    assert r.statut == "termine" and r.reponse == "Réponse après surcharge."


def test_erreur_definitive_non_reessayee():
    from app.compilateur import erreur_transitoire

    assert erreur_transitoire(RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert not erreur_transitoire(ValueError("API key not valid"))
