"""API FastAPI : workflows, exécutions, validation humaine."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import asynccontextmanager
from typing import Any, Callable, Optional

from fastapi import FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.compilateur import AgentCompile, compiler
from app.config import Parametres
from app.modeles import creer_modele
from app.diffusion import Canal, Registre
from app.moteur import config_execution, entree_decision, entree_message, executer
from app.production import FormatNonPrisEnCharge, apercu, fichiers_produits
from app.securite import AccesRefuse, ErreurOutil
from app.stockage import AppelOutilLigne, ExecutionLigne, Stockage, WorkflowLigne
from app.workflow import ErreurBloc, Workflow, WorkflowInvalide, resoudre_racine, valider


class DemandeExecution(BaseModel):
    message: str = Field(min_length=1)
    conversation_id: Optional[str] = Field(None, description="Pour garder la mémoire entre deux messages")


class Decision(BaseModel):
    approuve: bool
    motif: str = ""
    tout_le_tour: bool = Field(False, description="Autoriser aussi les écritures restantes du même tour")


class ReponseWorkflow(BaseModel):
    id: str
    name: str
    valide: bool
    erreurs: list[ErreurBloc]


class ReponseExecution(BaseModel):
    run_id: str
    workflow_id: str
    thread_id: str
    message: str = ""
    statut: str  # en_cours | en_attente | termine | erreur
    reponse: Optional[str] = None
    en_attente: Optional[dict] = None
    erreur: Optional[str] = None
    evenements: list[dict] = []


def creer_app(
    parametres: Optional[Parametres] = None,
    fabrique_modele: Callable[..., Any] = creer_modele,
) -> FastAPI:
    parametres = parametres or Parametres.depuis_env()
    stockage = Stockage(parametres.url_base)
    registre = Registre()

    @asynccontextmanager
    async def cycle_de_vie(app: FastAPI):
        connexion = sqlite3.connect(parametres.fichier_checkpoints, check_same_thread=False)
        app.state.checkpointer = SqliteSaver(connexion)
        yield
        connexion.close()

    app = FastAPI(title="AgentFlow", version="0.1.0", lifespan=cycle_de_vie)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def resume(wf: Workflow) -> ReponseWorkflow:
        erreurs = valider(wf, parametres.base_dir)
        return ReponseWorkflow(id=wf.id, name=wf.name, valide=not erreurs, erreurs=erreurs)

    def charger(workflow_id: str) -> Workflow:
        with stockage.session() as s:
            ligne = s.get(WorkflowLigne, workflow_id)
            if ligne is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"Workflow inconnu : {workflow_id}")
            return Workflow.model_validate(ligne.contenu)

    def compiler_ou_erreur(wf: Workflow) -> AgentCompile:
        try:
            return compiler(
                wf,
                app.state.checkpointer,
                base_dir=parametres.base_dir,
                fabrique_modele=fabrique_modele,
                journal=stockage.journaliser,
            )
        except WorkflowInvalide as erreur:
            raise HTTPException(
                422,
                {"message": "Workflow invalide", "erreurs": [e.model_dump() for e in erreur.erreurs]},
            )
        except Exception as erreur:  # clé d'API absente, fournisseur indisponible…
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Modèle indisponible : {erreur}")

    def derouler(run_id: str, agent: AgentCompile, entree: Any, canal: Canal, tour_auto: Optional[str] = None) -> None:
        """Exécute (ou reprend) l'agent en arrière-plan et publie chaque événement en direct.
        La base est mise à jour AVANT de publier l'événement qui clôt l'étape (pause, fin, erreur),
        pour qu'un client qui réagit tout de suite trouve déjà le bon statut.
        Avec `tour_auto`, les pauses suivantes du même tour sont approuvées sans attendre l'utilisateur."""
        with stockage.session() as s:
            thread_id = s.get(ExecutionLigne, run_id).thread_id
        config = config_execution(agent, thread_id, run_id)
        nouveaux, cloture = [], []
        statut, reponse, en_attente, erreur = "erreur", None, None, None
        try:
            while entree is not None:
                suite, entree = entree, None
                for evenement in executer(agent, suite, config):
                    if evenement["type"] == "interrupt" and tour_auto and evenement.get("tour") == tour_auto:
                        auto = {**evenement, "type": "validation_auto"}
                        nouveaux.append(auto)
                        canal.publier(auto)
                        entree = entree_decision(True)
                        continue
                    nouveaux.append(evenement)
                    if evenement["type"] == "interrupt":
                        statut, en_attente = "en_attente", evenement
                        cloture.append(evenement)
                    elif evenement["type"] == "end":
                        statut, reponse, en_attente = "termine", evenement["reponse"], None
                        cloture.append(evenement)
                    else:
                        canal.publier(evenement)
        except Exception as exc:
            statut, en_attente, erreur = "erreur", None, f"{type(exc).__name__} : {exc}"
            evenement = {"type": "erreur", "message": erreur}
            nouveaux.append(evenement)
            cloture.append(evenement)
        with stockage.session.begin() as s:
            ligne = s.get(ExecutionLigne, run_id)
            ligne.statut, ligne.reponse, ligne.en_attente, ligne.erreur = statut, reponse, en_attente, erreur
            ligne.evenements = [*ligne.evenements, *nouveaux]
        for evenement in cloture:
            canal.publier(evenement)

    def demarrer(
        run_id: str, agent: AgentCompile, entree: Any, attendre: bool, tour_auto: Optional[str] = None
    ) -> ReponseExecution:
        with stockage.session() as s:
            evenements = s.get(ExecutionLigne, run_id).evenements
        canal = registre.ouvrir(run_id, evenements)
        fil = threading.Thread(target=derouler, args=(run_id, agent, entree, canal, tour_auto), daemon=True)
        fil.start()
        if attendre:
            fil.join()
        with stockage.session() as s:
            return vers_reponse(s.get(ExecutionLigne, run_id))

    def vers_reponse(ligne: ExecutionLigne) -> ReponseExecution:
        return ReponseExecution(
            run_id=ligne.id,
            workflow_id=ligne.workflow_id,
            thread_id=ligne.thread_id,
            message=ligne.message,
            statut=ligne.statut,
            reponse=ligne.reponse,
            en_attente=ligne.en_attente,
            erreur=ligne.erreur,
            evenements=ligne.evenements,
        )

    @app.get("/sante")
    def sante() -> dict:
        return {"statut": "ok"}

    @app.get("/workflows")
    def lister_workflows() -> list[dict]:
        with stockage.session() as s:
            lignes = s.scalars(select(WorkflowLigne).order_by(WorkflowLigne.modifie_le.desc())).all()
            return [{"id": l.id, "name": l.name, "modifie_le": l.modifie_le.isoformat()} for l in lignes]

    @app.get("/dossiers")
    def lister_dossiers() -> list[str]:
        """Dossiers proposés comme racine d'un outil : workspace/ et ses sous-dossiers (2 niveaux)."""
        espace = resoudre_racine(parametres.base_dir, "workspace")
        if not espace.is_dir():
            return []
        dossiers = [espace, *sorted(d for d in espace.glob("*") if d.is_dir()),
                    *sorted(d for d in espace.glob("*/*") if d.is_dir())]
        return [d.relative_to(parametres.base_dir).as_posix() for d in dossiers if not d.name.startswith(".")]

    @app.post("/workflows", status_code=status.HTTP_201_CREATED, response_model=ReponseWorkflow)
    def creer_workflow(wf: Workflow) -> ReponseWorkflow:
        with stockage.session.begin() as s:
            if s.get(WorkflowLigne, wf.id) is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, f"Le workflow {wf.id} existe déjà (utilisez PUT).")
            s.add(WorkflowLigne(id=wf.id, name=wf.name, contenu=wf.model_dump(mode="json")))
        return resume(wf)

    @app.get("/workflows/{workflow_id}")
    def lire_workflow(workflow_id: str) -> dict:
        return charger(workflow_id).model_dump(mode="json")

    @app.put("/workflows/{workflow_id}", response_model=ReponseWorkflow)
    def enregistrer_workflow(workflow_id: str, wf: Workflow) -> ReponseWorkflow:
        if wf.id != workflow_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "L'id du corps ne correspond pas à l'URL.")
        with stockage.session.begin() as s:
            ligne = s.get(WorkflowLigne, workflow_id)
            if ligne is None:
                s.add(WorkflowLigne(id=wf.id, name=wf.name, contenu=wf.model_dump(mode="json")))
            else:
                ligne.name, ligne.contenu = wf.name, wf.model_dump(mode="json")
        return resume(wf)

    @app.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
    def supprimer_workflow(workflow_id: str) -> None:
        """Supprime le workflow, ses exécutions, leur journal et leurs points de sauvegarde."""
        with stockage.session.begin() as s:
            if s.get(WorkflowLigne, workflow_id) is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"Workflow inconnu : {workflow_id}")
            executions = s.scalars(select(ExecutionLigne).where(ExecutionLigne.workflow_id == workflow_id)).all()
            threads = {e.thread_id for e in executions}
            s.execute(delete(AppelOutilLigne).where(AppelOutilLigne.workflow_id == workflow_id))
            s.execute(delete(ExecutionLigne).where(ExecutionLigne.workflow_id == workflow_id))
            s.execute(delete(WorkflowLigne).where(WorkflowLigne.id == workflow_id))
        for thread_id in threads:
            app.state.checkpointer.delete_thread(thread_id)

    @app.post("/workflows/{workflow_id}/validate", response_model=ReponseWorkflow)
    def valider_workflow(workflow_id: str) -> ReponseWorkflow:
        return resume(charger(workflow_id))

    @app.post("/workflows/{workflow_id}/runs", response_model=ReponseExecution)
    def lancer(
        workflow_id: str,
        demande: DemandeExecution,
        attendre: bool = Query(False, description="Répondre seulement à la prochaine pause ou à la fin"),
    ) -> ReponseExecution:
        wf = charger(workflow_id)
        agent = compiler_ou_erreur(wf)
        run_id = uuid.uuid4().hex
        thread_id = demande.conversation_id if (agent.memoire and demande.conversation_id) else run_id
        with stockage.session.begin() as s:
            s.add(
                ExecutionLigne(
                    id=run_id,
                    workflow_id=wf.id,
                    thread_id=thread_id,
                    message=demande.message,
                    workflow_fige=wf.model_dump(mode="json"),
                    statut="en_cours",
                    evenements=[],
                )
            )
        return demarrer(run_id, agent, entree_message(demande.message), attendre)

    @app.post("/runs/{run_id}/decision", response_model=ReponseExecution)
    def decider(run_id: str, decision: Decision, attendre: bool = Query(False)) -> ReponseExecution:
        with stockage.session.begin() as s:
            ligne = s.get(ExecutionLigne, run_id)
            if ligne is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"Exécution inconnue : {run_id}")
            if ligne.statut != "en_attente":
                raise HTTPException(status.HTTP_409_CONFLICT, f"Aucune action en attente (statut : {ligne.statut}).")
            wf = Workflow.model_validate(ligne.workflow_fige)
            tour = (ligne.en_attente or {}).get("tour") if decision.approuve and decision.tout_le_tour else None
            ligne.statut, ligne.en_attente = "en_cours", None  # une seule décision par pause
        agent = compiler_ou_erreur(wf)
        return demarrer(run_id, agent, entree_decision(decision.approuve, decision.motif), attendre, tour)

    @app.get("/runs/{run_id}/events")
    def flux_evenements(
        run_id: str,
        depuis: int = Query(0, ge=0),
        dernier_id: Optional[str] = Header(None, alias="Last-Event-ID"),
    ) -> StreamingResponse:
        """Flux SSE : rejoue les événements déjà produits puis transmet la suite en direct,
        jusqu'à la fin ou une erreur. Une pause (interrupt) ne ferme pas le flux. Après une coupure,
        le navigateur renvoie Last-Event-ID et le flux reprend juste après, sans doublon."""
        if dernier_id and dernier_id.isdigit():
            depuis = max(depuis, int(dernier_id) + 1)
        with stockage.session() as s:
            ligne = s.get(ExecutionLigne, run_id)
            if ligne is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"Exécution inconnue : {run_id}")
            evenements, statut, erreur = list(ligne.evenements), ligne.statut, ligne.erreur
        canal = registre.obtenir(run_id) or registre.ouvrir(run_id, evenements)
        if statut == "erreur" and not canal.termine:  # exécution d'avant la diffusion en direct
            canal.publier({"type": "erreur", "message": erreur or "Erreur"})

        def generer():
            position = depuis
            yield "retry: 3000\n\n"
            while True:
                nouveaux, termine = canal.suite(position, delai=15)
                for evenement in nouveaux:
                    donnees = json.dumps(evenement, ensure_ascii=False, default=str)
                    yield f"id: {position}\nevent: {evenement['type']}\ndata: {donnees}\n\n"
                    position += 1
                if termine and position >= len(canal.evenements):
                    return
                if not nouveaux:
                    yield ": ping\n\n"

        return StreamingResponse(
            generer(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/runs/{run_id}", response_model=ReponseExecution)
    def lire_execution(run_id: str) -> ReponseExecution:
        with stockage.session() as s:
            ligne = s.get(ExecutionLigne, run_id)
            if ligne is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"Exécution inconnue : {run_id}")
            return vers_reponse(ligne)

    def execution_ou_404(s, run_id: str) -> ExecutionLigne:
        ligne = s.get(ExecutionLigne, run_id)
        if ligne is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Exécution inconnue : {run_id}")
        return ligne

    @app.get("/runs/{run_id}/appels")
    def journal(run_id: str) -> list[dict]:
        """Le journal des appels d'outils d'une exécution, dans l'ordre."""
        with stockage.session() as s:
            execution_ou_404(s, run_id)
            appels = s.scalars(
                select(AppelOutilLigne).where(AppelOutilLigne.run_id == run_id).order_by(AppelOutilLigne.id)
            ).all()
            return [
                {
                    "fonction": a.fonction,
                    "arguments": a.arguments,
                    "duree_ms": a.duree_ms,
                    "statut": a.statut,
                    "resultat": a.resultat,
                    "cree_le": a.cree_le.isoformat(),
                }
                for a in appels
            ]

    @app.get("/runs/{run_id}/fichiers")
    def fichiers_execution(run_id: str) -> list[str]:
        """Les fichiers écrits ou déplacés par une exécution et qui existent encore."""
        with stockage.session() as s:
            ligne = execution_ou_404(s, run_id)
            wf, evenements = Workflow.model_validate(ligne.workflow_fige), list(ligne.evenements)
        return fichiers_produits(wf, evenements, parametres.base_dir)

    @app.get("/fichiers/apercu")
    def apercu_fichier(chemin: str = Query(..., description="Chemin relatif, ex. workspace/data/resultats.xlsx")) -> dict:
        try:
            return apercu(parametres.base_dir, chemin)
        except AccesRefuse as erreur:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(erreur))
        except ErreurOutil as erreur:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(erreur))
        except FormatNonPrisEnCharge as erreur:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(erreur))

    @app.get("/fichiers/telecharger")
    def telecharger_fichier(chemin: str = Query(..., description="Chemin relatif, ex. workspace/data/resultats.xlsx")):
        """Télécharge un fichier du dossier de travail. Les écritures étant atomiques, le fichier est toujours complet."""
        try:
            fichier = resoudre_racine(parametres.base_dir, chemin)
        except AccesRefuse as erreur:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(erreur))
        if not fichier.is_file():
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Fichier introuvable : {chemin}")
        return FileResponse(fichier, filename=fichier.name)

    @app.get("/workflows/{workflow_id}/runs")
    def historique(workflow_id: str) -> list[dict]:
        with stockage.session() as s:
            lignes = s.scalars(
                select(ExecutionLigne)
                .where(ExecutionLigne.workflow_id == workflow_id)
                .order_by(ExecutionLigne.cree_le.desc())
            ).all()
            return [
                {
                    "run_id": l.id,
                    "message": l.message,
                    "statut": l.statut,
                    "reponse": l.reponse,
                    "nb_appels": sum(1 for e in l.evenements if e.get("type") == "tool_call"),
                    "cree_le": l.cree_le.isoformat(),
                }
                for l in lignes
            ]

    return app


app = creer_app()
