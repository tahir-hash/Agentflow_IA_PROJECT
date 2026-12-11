"""Création du modèle de langage décrit par le bloc Agent, et modèle simulé pour les tests."""
from __future__ import annotations

from typing import Any, Iterable, Optional

from langchain.chat_models import init_chat_model
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.workflow import AgentData, deduire_fournisseur


def creer_modele(agent: AgentData) -> BaseChatModel:
    fournisseur = deduire_fournisseur(agent)
    nom = agent.model.split(":", 1)[1] if agent.model.startswith(f"{fournisseur}:") else agent.model
    return init_chat_model(nom, model_provider=fournisseur, temperature=agent.temperature)


class ModeleScripte(BaseChatModel):
    """Modèle simulé, sans réseau : renvoie les réponses prévues, dans l'ordre."""

    reponses: list[AIMessage]
    appels: list[list[BaseMessage]] = []
    position: int = 0
    outils_lies: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "modele-scripte"

    def bind_tools(self, tools: Iterable[Any], **kwargs: Any) -> "ModeleScripte":
        self.outils_lies = [getattr(t, "name", str(t)) for t in tools]
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: Optional[list[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.appels.append(list(messages))
        if self.position >= len(self.reponses):
            raise RuntimeError("Le modèle simulé n'a plus de réponse prévue.")
        reponse = self.reponses[self.position]
        self.position += 1
        return ChatResult(generations=[ChatGeneration(message=reponse)])
