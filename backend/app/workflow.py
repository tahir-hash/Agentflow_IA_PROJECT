"""Contrat JSON du workflow (format React Flow) et sa validation."""
from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

from app.outils import FABRIQUES, ExcelConfig, FsConfig
from app.securite import AccesRefuse, chemin_sur

POIGNEE_OUTILS = "tools"
FOURNISSEURS = ("google_genai", "groq", "ollama")


class Position(BaseModel):
    x: float = 0
    y: float = 0


class _Noeud(BaseModel):
    # React Flow ajoute ses propres champs (measured, selected…) : on les ignore.
    model_config = ConfigDict(extra="ignore")
    id: str = Field(min_length=1)
    position: Position = Field(default_factory=Position)


class InputData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    welcome_message: str = ""


class AgentData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Optional[Literal["google_genai", "groq", "ollama"]] = None
    model: str = ""
    system_prompt: str = "Tu es un assistant utile."
    temperature: float = Field(0, ge=0, le=2)
    max_iterations: int = Field(10, ge=1, le=50)
    memory: bool = False


class OutputData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["text", "markdown"] = "markdown"


class NoeudEntree(_Noeud):
    type: Literal["input"]
    data: InputData = Field(default_factory=InputData)


class NoeudAgent(_Noeud):
    type: Literal["agent"]
    data: AgentData = Field(default_factory=AgentData)


class NoeudExcel(_Noeud):
    type: Literal["excel_tool"]
    data: ExcelConfig


class NoeudFichiers(_Noeud):
    type: Literal["fs_tool"]
    data: FsConfig


class NoeudSortie(_Noeud):
    type: Literal["output"]
    data: OutputData = Field(default_factory=OutputData)


Noeud = Annotated[
    Union[NoeudEntree, NoeudAgent, NoeudExcel, NoeudFichiers, NoeudSortie],
    Field(discriminator="type"),
]
NoeudOutil = Union[NoeudExcel, NoeudFichiers]


class Arete(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: Optional[str] = None
    source: str
    target: str
    sourceHandle: Optional[str] = None
    targetHandle: Optional[str] = None


class Workflow(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(min_length=1)
    nodes: list[Noeud] = Field(default_factory=list)
    edges: list[Arete] = Field(default_factory=list)

    def noeud(self, noeud_id: str):
        return next((n for n in self.nodes if n.id == noeud_id), None)

    def noeuds_de_type(self, type_: str) -> list:
        return [n for n in self.nodes if n.type == type_]

    def noeud_unique(self, type_: str):
        trouves = self.noeuds_de_type(type_)
        if len(trouves) != 1:
            raise WorkflowInvalide([ErreurBloc(message=f"Il faut exactement un bloc {type_} ({len(trouves)} trouvé(s)).")])
        return trouves[0]

    def relies_a(self, cible: str, poignee: Optional[str] = None) -> list:
        """Blocs dont une arête arrive sur `cible` (éventuellement sur une poignée précise)."""
        sources = [
            a.source for a in self.edges if a.target == cible and (poignee is None or a.targetHandle == poignee)
        ]
        return [n for n in self.nodes if n.id in sources]


class ErreurBloc(BaseModel):
    noeud_id: Optional[str] = None
    message: str


class WorkflowInvalide(Exception):
    def __init__(self, erreurs: list[ErreurBloc]):
        self.erreurs = erreurs
        super().__init__("; ".join(f"[{e.noeud_id or 'workflow'}] {e.message}" for e in erreurs))


def deduire_fournisseur(agent: AgentData) -> Optional[str]:
    if agent.provider:
        return agent.provider
    prefixe, _, reste = agent.model.partition(":")
    if reste and prefixe in FOURNISSEURS:
        return prefixe
    if agent.model.startswith("gemini"):
        return "google_genai"
    return None


def resoudre_racine(base_dir: Path, racine: str) -> Path:
    """Le dossier racine d'un outil doit rester dans <base>/workspace."""
    espace = (base_dir / "workspace").resolve()
    chemin = chemin_sur(base_dir, racine)
    if not chemin.is_relative_to(espace):
        raise AccesRefuse(f"Le dossier racine doit être dans workspace/ : {racine}")
    return chemin


def valider(wf: Workflow, base_dir: Path) -> list[ErreurBloc]:
    erreurs: list[ErreurBloc] = []
    ids = [n.id for n in wf.nodes]
    for doublon in sorted({i for i in ids if ids.count(i) > 1}):
        erreurs.append(ErreurBloc(noeud_id=doublon, message="Identifiant de bloc en double."))

    for arete in wf.edges:
        for extremite in (arete.source, arete.target):
            if extremite not in ids:
                erreurs.append(ErreurBloc(message=f"Arête vers un bloc inexistant : {extremite}"))

    agents = wf.noeuds_de_type("agent")
    if len(agents) != 1:
        erreurs.append(ErreurBloc(message=f"Il faut exactement un bloc Agent ({len(agents)} trouvé(s))."))
    agent = agents[0] if len(agents) == 1 else None

    if agent:
        if not agent.data.model.strip():
            erreurs.append(ErreurBloc(noeud_id=agent.id, message="Agent sans modèle."))
        elif deduire_fournisseur(agent.data) is None:
            erreurs.append(
                ErreurBloc(
                    noeud_id=agent.id,
                    message=f"Fournisseur inconnu pour {agent.data.model} : précisez provider ({', '.join(FOURNISSEURS)}).",
                )
            )
        if not agent.data.system_prompt.strip():
            erreurs.append(ErreurBloc(noeud_id=agent.id, message="Prompt système vide."))

    for entree in wf.noeuds_de_type("input"):
        if not agent or not any(a.source == entree.id and a.target == agent.id for a in wf.edges):
            erreurs.append(ErreurBloc(noeud_id=entree.id, message="Entrée non reliée à l'Agent."))
    if not wf.noeuds_de_type("input"):
        erreurs.append(ErreurBloc(message="Il manque un bloc Entrée."))

    for sortie in wf.noeuds_de_type("output"):
        if not agent or not any(a.source == agent.id and a.target == sortie.id for a in wf.edges):
            erreurs.append(ErreurBloc(noeud_id=sortie.id, message="Sortie non reliée à l'Agent."))

    for noeud in wf.nodes:
        if noeud.type not in FABRIQUES:
            continue
        relie = agent and any(
            a.source == noeud.id and a.target == agent.id and a.targetHandle == POIGNEE_OUTILS for a in wf.edges
        )
        if not relie:
            erreurs.append(ErreurBloc(noeud_id=noeud.id, message="Outil non relié à la poignée « outils » de l'Agent."))
        try:
            if not resoudre_racine(base_dir, noeud.data.root).is_dir():
                erreurs.append(ErreurBloc(noeud_id=noeud.id, message=f"Dossier inexistant : {noeud.data.root}"))
        except AccesRefuse as erreur:
            erreurs.append(ErreurBloc(noeud_id=noeud.id, message=str(erreur)))

    if agent:
        types_relies = [n.type for n in wf.relies_a(agent.id, poignee=POIGNEE_OUTILS)]
        for type_ in sorted({t for t in types_relies if types_relies.count(t) > 1}):
            erreurs.append(ErreurBloc(noeud_id=agent.id, message=f"Un seul bloc {type_} peut être relié à l'Agent."))

    for arete in wf.edges:
        if arete.targetHandle == POIGNEE_OUTILS:
            source = wf.noeud(arete.source)
            if source is not None and source.type not in FABRIQUES:
                erreurs.append(
                    ErreurBloc(noeud_id=arete.source, message="Seul un bloc outil peut se brancher sur « outils ».")
                )
    return erreurs
