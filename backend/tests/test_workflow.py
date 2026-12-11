import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.workflow import Workflow, valider

WF_NOTES = json.loads((Path(__file__).resolve().parents[1] / "workflows" / "wf-notes.json").read_text("utf-8"))


def wf(**modifs) -> dict:
    donnees = copy.deepcopy(WF_NOTES)
    donnees.update(modifs)
    return donnees


def bloc(donnees: dict, noeud_id: str) -> dict:
    return next(n for n in donnees["nodes"] if n["id"] == noeud_id)


def messages(donnees: dict, base: Path) -> list[tuple]:
    return [(e.noeud_id, e.message) for e in valider(Workflow.model_validate(donnees), base)]


def test_workflow_de_reference_valide(espace):
    assert messages(wf(), espace.parent) == []


def test_champs_react_flow_ignores():
    donnees = wf()
    donnees["nodes"][0].update({"measured": {"width": 100}, "selected": True})
    Workflow.model_validate(donnees)


def test_type_de_bloc_inconnu_refuse():
    donnees = wf()
    donnees["nodes"].append({"id": "x", "type": "shell_tool", "data": {}})
    with pytest.raises(ValidationError):
        Workflow.model_validate(donnees)


def test_parametre_inconnu_refuse():
    donnees = wf()
    bloc(donnees, "excel")["data"]["alow_write"] = True  # faute de frappe
    with pytest.raises(ValidationError):
        Workflow.model_validate(donnees)


def test_agent_sans_modele(espace):
    donnees = wf()
    bloc(donnees, "agent")["data"]["model"] = ""
    assert ("agent", "Agent sans modèle.") in messages(donnees, espace.parent)


def test_fournisseur_deduit_ou_exige(espace):
    donnees = wf()
    del bloc(donnees, "agent")["data"]["provider"]
    assert messages(donnees, espace.parent) == []  # gemini-* → google_genai
    bloc(donnees, "agent")["data"]["model"] = "llama-3.3-70b"
    assert any("Fournisseur inconnu" in m for _, m in messages(donnees, espace.parent))
    bloc(donnees, "agent")["data"]["model"] = "groq:llama-3.3-70b"
    assert messages(donnees, espace.parent) == []


def test_outil_non_relie(espace):
    donnees = wf(edges=[e for e in WF_NOTES["edges"] if e["source"] != "fs"])
    assert ("fs", "Outil non relié à la poignée « outils » de l'Agent.") in messages(donnees, espace.parent)


def test_outil_relie_sans_poignee(espace):
    donnees = wf()
    for arete in donnees["edges"]:
        if arete["source"] == "excel":
            arete.pop("targetHandle")
    assert any(n == "excel" for n, _ in messages(donnees, espace.parent))


def test_dossier_inexistant_ou_hors_workspace(espace):
    donnees = wf()
    bloc(donnees, "excel")["data"]["root"] = "workspace/absent"
    bloc(donnees, "fs")["data"]["root"] = "../.."
    erreurs = messages(donnees, espace.parent)
    assert ("excel", "Dossier inexistant : workspace/absent") in erreurs
    assert any(n == "fs" and "interdite" in m for n, m in erreurs)
    bloc(donnees, "fs")["data"]["root"] = "fixtures"
    assert any(n == "fs" and "workspace/" in m for n, m in messages(donnees, espace.parent))


def test_deux_agents_et_aretes_orphelines(espace):
    donnees = wf()
    donnees["nodes"].append({"id": "agent2", "type": "agent", "data": {"model": "gemini-x"}})
    donnees["edges"].append({"source": "fantome", "target": "agent"})
    erreurs = [m for _, m in messages(donnees, espace.parent)]
    assert "Il faut exactement un bloc Agent (2 trouvé(s))." in erreurs
    assert "Arête vers un bloc inexistant : fantome" in erreurs


def test_bloc_non_outil_sur_poignee_outils(espace):
    donnees = wf()
    donnees["edges"].append({"source": "in", "target": "agent", "targetHandle": "tools"})
    assert ("in", "Seul un bloc outil peut se brancher sur « outils ».") in messages(donnees, espace.parent)
