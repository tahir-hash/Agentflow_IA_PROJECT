from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND / ".env")


@dataclass(frozen=True)
class Parametres:
    base_dir: Path  # contient workspace/ ; les dossiers racines des outils y sont résolus
    url_base: str
    fichier_checkpoints: Path

    @classmethod
    def depuis_env(cls) -> "Parametres":
        base = Path(os.environ.get("AGENTFLOW_BASE", BACKEND)).resolve()
        donnees = Path(os.environ.get("AGENTFLOW_DONNEES", base / "var")).resolve()
        donnees.mkdir(parents=True, exist_ok=True)
        return cls(
            base_dir=base,
            url_base=f"sqlite:///{donnees / 'agentflow.db'}",
            fichier_checkpoints=donnees / "checkpoints.db",
        )
