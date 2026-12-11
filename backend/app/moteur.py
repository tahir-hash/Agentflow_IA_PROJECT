"""Exécution d'un agent compilé, traduite en événements pour l'interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Optional

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from app.compilateur import AgentCompile


def texte_de(message: Any) -> str:
    contenu = getattr(message, "content", "")
    if isinstance(contenu, str):
        return contenu
    morceaux = []
    for partie in contenu or []:
        if isinstance(partie, str):
            morceaux.append(partie)
        elif isinstance(partie, dict) and partie.get("type") == "text":
            morceaux.append(partie.get("text", ""))
    return "".join(morceaux)


def entree_message(message: str) -> dict:
    return {"messages": [HumanMessage(message)], "iterations": 0, "refusees": {}}


def entree_decision(approuve: bool, motif: str = "") -> Command:
    return Command(resume={"approuve": approuve, "motif": motif})


def config_execution(agent: AgentCompile, thread_id: str, run_id: str) -> dict:
    return {
        "configurable": {"thread_id": thread_id, "run_id": run_id},
        "recursion_limit": agent.limite_recursion,
    }


def executer(agent: AgentCompile, entree: Any, config: dict) -> Iterator[dict]:
    """Événements : node_start, tool_call, tool_result, interrupt, message, end."""
    for mode, morceau in agent.graphe.stream(entree, config, stream_mode=["tasks", "updates"]):
        if mode == "tasks":
            if "result" not in morceau and "error" not in morceau:
                nom = morceau["name"]
                yield {"type": "node_start", "noeud": nom, "bloc": agent.agent_id if nom == "modele" else None}
            continue

        for noeud, maj in morceau.items():
            if noeud == "__interrupt__":
                for itr in maj:
                    yield {**itr.value, "type": "interrupt", "id": itr.id,
                           "bloc": agent.bloc_par_outil.get(itr.value.get("outil"))}
                continue
            for message in (maj or {}).get("messages", []):
                if isinstance(message, AIMessage):
                    if texte_de(message).strip():
                        yield {"type": "message", "bloc": agent.agent_id, "contenu": texte_de(message)}
                    for appel in message.tool_calls:
                        yield {"type": "tool_call", "bloc": agent.bloc_par_outil.get(appel["name"]),
                               "id": appel["id"], "outil": appel["name"], "arguments": appel["args"]}
                elif isinstance(message, ToolMessage):
                    yield {"type": "tool_result", "bloc": agent.bloc_par_outil.get(message.name),
                           "id": message.tool_call_id, "outil": message.name,
                           "statut": message.status, "resultat": texte_de(message)}

    etat = agent.graphe.get_state(config)
    if not etat.next:
        derniers = etat.values.get("messages", [])
        reponse = texte_de(derniers[-1]) if derniers and isinstance(derniers[-1], AIMessage) else ""
        yield {"type": "end", "reponse": reponse}


@dataclass
class Resultat:
    statut: str  # termine | en_attente
    evenements: list[dict] = field(default_factory=list)
    reponse: Optional[str] = None
    en_attente: Optional[dict] = None


def executer_tout(agent: AgentCompile, entree: Any, config: dict) -> Resultat:
    resultat = Resultat(statut="en_attente")
    for evenement in executer(agent, entree, config):
        resultat.evenements.append(evenement)
        if evenement["type"] == "interrupt":
            resultat.en_attente = evenement
        elif evenement["type"] == "end":
            resultat.statut, resultat.reponse, resultat.en_attente = "termine", evenement["reponse"], None
    return resultat
