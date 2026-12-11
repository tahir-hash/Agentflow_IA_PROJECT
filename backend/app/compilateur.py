"""Compilateur : workflow JSON validé → graphe LangGraph exécutable."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Annotated, Any, Callable, Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import RetryPolicy, interrupt
from typing_extensions import TypedDict

from app.modeles import creer_modele
from app.outils import FABRIQUES
from app.workflow import POIGNEE_OUTILS, AgentData, ErreurBloc, Workflow, WorkflowInvalide, resoudre_racine, valider

journal_par_defaut = logging.getLogger("agentflow.outils")
Journal = Callable[[dict], None]


class Etat(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    refusees: dict[str, str]  # tool_call_id → motif du refus
    iterations: int


class AgentCompile:
    """Le graphe compilé, et la carte outil → bloc utile pour les événements."""

    def __init__(self, graphe, agent_id: str, bloc_par_outil: dict[str, str], agent: AgentData):
        self.graphe = graphe
        self.agent_id = agent_id
        self.bloc_par_outil = bloc_par_outil
        self.memoire = agent.memory
        # modele → validation → outils = 3 super-étapes par itération
        self.limite_recursion = 3 * agent.max_iterations + 5


def lire_decision(decision: Any) -> tuple[bool, str]:
    if isinstance(decision, bool):
        return decision, ""
    if isinstance(decision, dict):
        return bool(decision.get("approuve")), str(decision.get("motif") or "")
    raise ValueError(f"Décision illisible : {decision!r} (attendu : {{'approuve': true|false, 'motif': '…'}})")


MARQUEURS_TRANSITOIRES = ("429", "500", "502", "503", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded", "timeout")


def erreur_transitoire(erreur: Exception) -> bool:
    """Surcharge ou quota momentané du fournisseur : on réessaie ; une vraie erreur remonte."""
    if isinstance(erreur, (ConnectionError, TimeoutError)):
        return True
    texte = str(erreur)
    return any(m.lower() in texte.lower() for m in MARQUEURS_TRANSITOIRES)


REESSAI_MODELE = RetryPolicy(max_attempts=5, initial_interval=2.0, backoff_factor=2.0, retry_on=erreur_transitoire)


def appeler_modele(modele: BaseChatModel, agent: AgentData):
    def modele_noeud(etat: Etat) -> dict:
        n = etat.get("iterations", 0)
        if n >= agent.max_iterations:
            return {
                "messages": [
                    AIMessage(content=f"Arrêt : nombre maximal d'itérations ({agent.max_iterations}) atteint.")
                ]
            }
        reponse = modele.invoke([SystemMessage(agent.system_prompt), *etat["messages"]])
        return {"messages": [reponse], "iterations": n + 1}

    return modele_noeud


def aiguiller(etat: Etat) -> str:
    dernier = etat["messages"][-1]
    return "validation" if isinstance(dernier, AIMessage) and dernier.tool_calls else END


def valider_ecritures(outils_par_nom: dict):
    def validation_noeud(etat: Etat) -> dict:
        dernier = etat["messages"][-1]
        a_valider = [
            appel
            for appel in dernier.tool_calls
            if (getattr(outils_par_nom.get(appel["name"]), "metadata", None) or {}).get("validation_humaine")
        ]
        refusees: dict[str, str] = {}
        for i, appel in enumerate(a_valider):
            # Une interruption par écriture ; à la reprise, les décisions déjà prises sont rejouées dans l'ordre.
            # « tour » = le message du modèle qui a demandé ces écritures ; « restants » = celles encore à valider.
            decision = interrupt(
                {
                    "type": "validation",
                    "tool_call_id": appel["id"],
                    "outil": appel["name"],
                    "arguments": appel["args"],
                    "question": f"Autoriser {appel['name']} ?",
                    "tour": dernier.id,
                    "restants": [a["id"] for a in a_valider[i:]],
                }
            )
            approuve, motif = lire_decision(decision)
            if not approuve:
                refusees[appel["id"]] = motif or "refusé par l'utilisateur"
        return {"refusees": refusees}

    return validation_noeud


def intercepteur(workflow_id: str, journal: Journal):
    """Autour de chaque appel d'outil : refus éventuel, mesure de durée, journalisation."""

    def envelopper(requete, executer):
        appel = requete.tool_call
        etat = requete.state if isinstance(requete.state, dict) else {}
        motif = (etat.get("refusees") or {}).get(appel["id"])
        debut = time.perf_counter()
        if motif is not None:
            resultat = ToolMessage(
                content=f"Action refusée par l'utilisateur ({motif}). Ne la relance pas sans nouvelle consigne.",
                tool_call_id=appel["id"],
                name=appel["name"],
                status="error",
            )
        else:
            resultat = executer(requete)
        contenu = str(getattr(resultat, "content", resultat))
        config = getattr(getattr(requete, "runtime", None), "config", None) or {}
        journal(
            {
                "workflow_id": workflow_id,
                "run_id": (config.get("configurable") or {}).get("run_id"),
                "fonction": appel["name"],
                "arguments": appel["args"],
                "duree_ms": round((time.perf_counter() - debut) * 1000, 1),
                "statut": "refuse" if motif is not None else ("erreur" if contenu.startswith(("Erreur", "Refusé")) else "ok"),
                "resultat": contenu[:2000],
            }
        )
        return resultat

    return envelopper


def compiler(
    wf: Workflow,
    checkpointer,
    *,
    base_dir: Path,
    fabrique_modele: Callable[[AgentData], BaseChatModel] = creer_modele,
    journal: Optional[Journal] = None,
) -> AgentCompile:
    erreurs = valider(wf, base_dir)
    if erreurs:
        raise WorkflowInvalide(erreurs)

    agent = wf.noeud_unique("agent")
    outils, bloc_par_outil = [], {}
    for bloc in wf.relies_a(agent.id, poignee=POIGNEE_OUTILS):
        config = bloc.data.model_copy(update={"root": str(resoudre_racine(base_dir, bloc.data.root))})
        for outil in FABRIQUES[bloc.type](config):
            if outil.name in bloc_par_outil:
                raise WorkflowInvalide([ErreurBloc(noeud_id=bloc.id, message=f"Outil en double : {outil.name}")])
            outils.append(outil)
            bloc_par_outil[outil.name] = bloc.id

    modele = fabrique_modele(agent.data)
    if outils:
        modele = modele.bind_tools(outils)

    journaliser = journal or (lambda entree: journal_par_defaut.info("%s", entree))
    graphe = StateGraph(Etat)
    graphe.add_node("modele", appeler_modele(modele, agent.data), retry_policy=REESSAI_MODELE)
    graphe.add_node("validation", valider_ecritures({o.name: o for o in outils}))
    graphe.add_node("outils", ToolNode(outils, wrap_tool_call=intercepteur(wf.id, journaliser)))
    graphe.add_edge(START, "modele")
    graphe.add_conditional_edges("modele", aiguiller, ["validation", END])
    graphe.add_edge("validation", "outils")
    graphe.add_edge("outils", "modele")
    return AgentCompile(graphe.compile(checkpointer=checkpointer), agent.id, bloc_par_outil, agent.data)
