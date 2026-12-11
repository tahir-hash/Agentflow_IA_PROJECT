"""Démonstration en terminal : compile un workflow JSON et dialogue avec l'agent.

    python -m scripts.demo                       # scénario imposé, workflows/wf-notes.json
    python -m scripts.demo -m "Liste les feuilles de notes_M2GL.xlsx"
"""
import argparse
import json
import sys
import uuid
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from app.compilateur import compiler
from app.config import BACKEND
from app.moteur import config_execution, entree_decision, entree_message, executer
from app.workflow import Workflow, WorkflowInvalide

SCENARIO = (
    "Calcule la moyenne de chaque étudiant, ajoute une colonne Moyenne, crée resultats.xlsx "
    "avec le classement, puis range les anciens fichiers dans un dossier archives"
)


def court(valeur, n=300) -> str:
    texte = valeur if isinstance(valeur, str) else json.dumps(valeur, ensure_ascii=False)
    return texte if len(texte) <= n else texte[:n] + " …"


def afficher(evenement: dict) -> None:
    t = evenement["type"]
    if t == "node_start":
        print(f"\n▶ {evenement['noeud']}")
    elif t == "tool_call":
        print(f"  🔧 {evenement['outil']}({court(evenement['arguments'])})")
    elif t == "tool_result":
        print(f"  ↳ {court(evenement['resultat'])}")
    elif t == "message":
        print(f"\n🤖 {evenement['contenu']}")
    elif t == "interrupt":
        print(f"\n⏸  Validation : {evenement['outil']}\n   {court(evenement['arguments'], 800)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-w", "--workflow", default=str(BACKEND / "workflows" / "wf-notes.json"))
    parser.add_argument("-m", "--message", default=SCENARIO)
    args = parser.parse_args()

    wf = Workflow.model_validate_json(Path(args.workflow).read_text("utf-8"))
    try:
        agent = compiler(wf, InMemorySaver(), base_dir=BACKEND)
    except WorkflowInvalide as erreur:
        sys.exit(f"Workflow invalide : {erreur}")
    except Exception as erreur:
        sys.exit(f"Modèle indisponible (clé d'API dans .env ?) : {erreur}")

    run_id = uuid.uuid4().hex
    config = config_execution(agent, thread_id=run_id, run_id=run_id)  # même thread : la conversation continue
    entree = entree_message(args.message)
    print(f"👤 {args.message}")
    while True:
        en_attente = False
        try:
            for evenement in executer(agent, entree, config):
                afficher(evenement)
                en_attente = en_attente or evenement["type"] == "interrupt"
        except Exception as erreur:
            sys.exit(f"\n❌ Exécution interrompue : {type(erreur).__name__} : {str(erreur)[:300]}")
        if not en_attente:
            suite = input("\n👤 Message suivant (Entrée pour quitter) : ").strip()
            if not suite:
                break
            entree = entree_message(suite)
            continue
        reponse = input("   Approuver ? [o/N] ").strip().lower()
        motif = "" if reponse in ("o", "oui", "y") else input("   Motif du refus : ").strip()
        entree = entree_decision(reponse in ("o", "oui", "y"), motif)


if __name__ == "__main__":
    main()
