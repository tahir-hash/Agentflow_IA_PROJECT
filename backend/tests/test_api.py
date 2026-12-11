import copy
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.api import creer_app
from app.config import Parametres
from app.modeles import ModeleScripte
from tests.test_compilateur import appel
from tests.test_workflow import WF_NOTES, bloc


@pytest.fixture
def client_et_modele(espace, tmp_path):
    modele = ModeleScripte(
        reponses=[
            AIMessage("", tool_calls=[appel("fs_creer_dossier", {"dossier": "archives"}, "c1")]),
            AIMessage("Dossier archives créé."),
        ]
    )
    parametres = Parametres(
        base_dir=espace.parent,
        url_base=f"sqlite:///{tmp_path / 'app.db'}",
        fichier_checkpoints=tmp_path / "checkpoints.db",
    )
    with TestClient(creer_app(parametres, fabrique_modele=lambda _: modele)) as client:
        yield client, modele


def test_creation_execution_et_decision(client_et_modele, espace):
    client, _ = client_et_modele
    reponse = client.post("/workflows", json=WF_NOTES)
    assert reponse.status_code == 201 and reponse.json()["valide"] is True
    assert client.post("/workflows", json=WF_NOTES).status_code == 409

    run = client.post("/workflows/wf-notes/runs?attendre=true", json={"message": "Crée un dossier archives"}).json()
    assert run["statut"] == "en_attente" and run["en_attente"]["outil"] == "fs_creer_dossier"
    assert not (espace / "archives").exists()

    fin = client.post(f"/runs/{run['run_id']}/decision?attendre=true", json={"approuve": True}).json()
    assert fin["statut"] == "termine" and fin["reponse"] == "Dossier archives créé."
    assert (espace / "archives").is_dir()
    types = [e["type"] for e in fin["evenements"]]
    assert {"node_start", "tool_call", "interrupt", "tool_result", "message", "end"} <= set(types)

    assert client.post(f"/runs/{run['run_id']}/decision", json={"approuve": True}).status_code == 409
    historique = client.get("/workflows/wf-notes/runs").json()
    assert historique[0]["statut"] == "termine" and historique[0]["nb_appels"] == 1
    assert client.get("/workflows").json()[0]["id"] == "wf-notes"
    assert "workspace/data" in client.get("/dossiers").json()


def test_workflow_invalide(client_et_modele):
    client, _ = client_et_modele
    donnees = copy.deepcopy(WF_NOTES)
    bloc(donnees, "agent")["data"]["model"] = ""
    reponse = client.post("/workflows", json=donnees)
    assert reponse.status_code == 201 and reponse.json()["valide"] is False
    refus = client.post("/workflows/wf-notes/runs", json={"message": "x"})
    assert refus.status_code == 422
    assert refus.json()["detail"]["erreurs"][0]["noeud_id"] == "agent"


def test_json_mal_forme_et_inconnu(client_et_modele):
    client, _ = client_et_modele
    assert client.post("/workflows", json={"id": "x"}).status_code == 422
    assert client.post("/workflows/absent/runs", json={"message": "x"}).status_code == 404
    assert client.put("/workflows/autre", json=WF_NOTES).status_code == 400


def lire_sse(reponse, arret):
    """Lit un flux SSE jusqu'à l'événement `arret` (inclus)."""
    evenements, courant = [], {}
    for ligne in reponse.iter_lines():
        if ligne.startswith("data: "):
            courant = json.loads(ligne[6:])
        elif ligne == "" and courant:
            evenements.append(courant)
            if courant["type"] == arret:
                return evenements
            courant = {}
    return evenements


@pytest.fixture
def serveur(espace, tmp_path):
    """Un vrai serveur uvicorn : le client de test de Starlette attend la fin d'une réponse,
    or un flux SSE reste ouvert pendant une pause."""
    import socket
    import threading
    import time

    import uvicorn

    modele = ModeleScripte(reponses=[
        AIMessage("", tool_calls=[appel("fs_creer_dossier", {"dossier": "archives"}, "c1")]),
        AIMessage("Dossier archives créé."),
    ])
    parametres = Parametres(base_dir=espace.parent, url_base=f"sqlite:///{tmp_path / 's.db'}",
                            fichier_checkpoints=tmp_path / "sc.db")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    serveur = uvicorn.Server(uvicorn.Config(creer_app(parametres, fabrique_modele=lambda _: modele),
                                            host="127.0.0.1", port=port, log_level="warning"))
    fil = threading.Thread(target=serveur.run, daemon=True)
    fil.start()
    while not serveur.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    serveur.should_exit = True
    fil.join(timeout=5)


def test_flux_sse_en_direct(serveur, espace):
    import httpx

    with httpx.Client(base_url=serveur, timeout=10) as client:
        client.post("/workflows", json=WF_NOTES)
        run = client.post("/workflows/wf-notes/runs", json={"message": "Crée un dossier archives"}).json()
        assert run["statut"] in ("en_cours", "en_attente")

        with client.stream("GET", f"/runs/{run['run_id']}/events") as flux:
            assert flux.headers["content-type"].startswith("text/event-stream")
            avant = lire_sse(flux, "interrupt")  # le flux reste ouvert : on le quitte nous-mêmes
        assert avant[-1]["type"] == "interrupt" and avant[-1]["outil"] == "fs_creer_dossier"
        assert {"node_start", "tool_call"} <= {e["type"] for e in avant}
        assert client.get(f"/runs/{run['run_id']}").json()["statut"] == "en_attente"
        assert not (espace / "archives").exists()

        with client.stream("GET", f"/runs/{run['run_id']}/events?depuis={len(avant)}") as flux:
            assert client.post(f"/runs/{run['run_id']}/decision", json={"approuve": True}).status_code == 200
            apres = lire_sse(flux, "end")  # la suite arrive en direct sur le flux déjà ouvert
        assert apres[-1]["type"] == "end" and apres[-1]["reponse"] == "Dossier archives créé."
        assert (espace / "archives").is_dir()

        with client.stream("GET", f"/runs/{run['run_id']}/events") as flux:  # rejeu complet, puis fermeture
            assert lire_sse(flux, "end") == avant + apres


def test_erreur_du_modele_publiee(espace, tmp_path):
    class ModeleEnPanne(ModeleScripte):
        def _generate(self, *a, **k):
            raise ValueError("clé invalide")

    parametres = Parametres(base_dir=espace.parent, url_base=f"sqlite:///{tmp_path / 'a.db'}",
                            fichier_checkpoints=tmp_path / "c.db")
    with TestClient(creer_app(parametres, fabrique_modele=lambda _: ModeleEnPanne(reponses=[]))) as client:
        client.post("/workflows", json=WF_NOTES)
        run = client.post("/workflows/wf-notes/runs?attendre=true", json={"message": "x"}).json()
        assert run["statut"] == "erreur" and "clé invalide" in run["erreur"]
        with client.stream("GET", f"/runs/{run['run_id']}/events") as flux:
            assert lire_sse(flux, "erreur")[-1]["type"] == "erreur"


def test_tout_autoriser_le_tour(espace, tmp_path):
    """« Tout autoriser » approuve les écritures restantes du même tour, et seulement celles-là."""
    modele = ModeleScripte(reponses=[
        AIMessage("", tool_calls=[appel("fs_creer_dossier", {"dossier": d}, f"c{d}") for d in ("a", "b", "c")]),
        AIMessage("", tool_calls=[appel("fs_creer_dossier", {"dossier": "d"}, "cd")]),
        AIMessage("Fini."),
    ])
    parametres = Parametres(base_dir=espace.parent, url_base=f"sqlite:///{tmp_path / 't.db'}",
                            fichier_checkpoints=tmp_path / "tc.db")
    with TestClient(creer_app(parametres, fabrique_modele=lambda _: modele)) as client:
        client.post("/workflows", json=WF_NOTES)
        run = client.post("/workflows/wf-notes/runs?attendre=true", json={"message": "x"}).json()
        assert run["en_attente"]["restants"] == ["ca", "cb", "cc"]
        suite = client.post(f"/runs/{run['run_id']}/decision?attendre=true",
                            json={"approuve": True, "tout_le_tour": True}).json()
        assert suite["statut"] == "en_attente" and suite["en_attente"]["tool_call_id"] == "cd"  # tour suivant : pause
        assert [e["tool_call_id"] for e in suite["evenements"] if e["type"] == "validation_auto"] == ["cb", "cc"]
        assert all((espace / d).is_dir() for d in "abc") and not (espace / "d").exists()
        fin = client.post(f"/runs/{run['run_id']}/decision?attendre=true", json={"approuve": False}).json()
        assert fin["statut"] == "termine" and not (espace / "d").exists()

        appels = client.get(f"/runs/{run['run_id']}/appels").json()
        assert [(a["fonction"], a["statut"]) for a in appels][-1] == ("fs_creer_dossier", "refuse")
        assert len(appels) == 4 and all(a["duree_ms"] >= 0 for a in appels)


def test_fichiers_produits_et_apercu(client_et_modele, espace):
    client, modele = client_et_modele
    modele.reponses[:] = [
        AIMessage("", tool_calls=[appel("excel_creer_classeur", {"fichier": "resultats.xlsx",
                  "feuilles": [{"nom": "Classement", "en_tetes": ["Rang", "Nom"]}]}, "k1")]),
        AIMessage("", tool_calls=[appel("excel_lire_plage", {"fichier": "absent.xlsx", "feuille": "x"}, "k2")]),
        AIMessage("Fait."),
    ]
    client.post("/workflows", json=WF_NOTES)
    run = client.post("/workflows/wf-notes/runs?attendre=true", json={"message": "x"}).json()
    client.post(f"/runs/{run['run_id']}/decision?attendre=true", json={"approuve": True})
    assert client.get(f"/runs/{run['run_id']}/fichiers").json() == ["workspace/data/resultats.xlsx"]

    vue = client.get("/fichiers/apercu", params={"chemin": "workspace/data/resultats.xlsx"}).json()
    assert vue["type"] == "excel" and vue["feuilles"][0]["lignes"] == [["Rang", "Nom"]]
    texte = client.get("/fichiers/apercu", params={"chemin": "workspace/lisezmoi.txt"}).json()
    assert texte["texte"].startswith("Dossier")
    assert client.get("/fichiers/apercu", params={"chemin": "workspace/../../etc/passwd"}).status_code == 403
    assert client.get("/fichiers/apercu", params={"chemin": "fixtures/notes_M2GL.xlsx"}).status_code == 403
    assert client.get("/fichiers/apercu", params={"chemin": "workspace/absent.xlsx"}).status_code == 404

    telechargement = client.get("/fichiers/telecharger", params={"chemin": "workspace/data/resultats.xlsx"})
    assert telechargement.status_code == 200
    assert telechargement.content == (espace / "data" / "resultats.xlsx").read_bytes()
    assert 'filename="resultats.xlsx"' in telechargement.headers["content-disposition"]
    assert client.get("/fichiers/telecharger", params={"chemin": "workspace/../../etc/passwd"}).status_code == 403
    assert client.get("/fichiers/telecharger", params={"chemin": "fixtures/notes_M2GL.xlsx"}).status_code == 403
    assert client.get("/fichiers/telecharger", params={"chemin": "workspace/absent.xlsx"}).status_code == 404


def test_supprimer_workflow(client_et_modele, espace):
    client, _ = client_et_modele
    client.post("/workflows", json=WF_NOTES)
    run = client.post("/workflows/wf-notes/runs?attendre=true", json={"message": "x"}).json()
    assert client.delete("/workflows/wf-notes").status_code == 204
    assert client.get("/workflows/wf-notes").status_code == 404
    assert client.get(f"/runs/{run['run_id']}").status_code == 404
    assert client.get("/workflows").json() == []
    assert client.delete("/workflows/wf-notes").status_code == 404
