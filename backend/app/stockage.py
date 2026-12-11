"""Persistance SQLite (SQLAlchemy) : workflows, exécutions, journal des appels d'outils."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Float, ForeignKey, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class WorkflowLigne(Base):
    __tablename__ = "workflows"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    contenu: Mapped[dict] = mapped_column(JSON)
    cree_le: Mapped[datetime] = mapped_column(default=maintenant)
    modifie_le: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant)


class ExecutionLigne(Base):
    __tablename__ = "executions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflows.id"), index=True)
    thread_id: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    workflow_fige: Mapped[dict] = mapped_column(JSON)  # le workflow tel qu'il était au lancement
    statut: Mapped[str] = mapped_column(String(20), default="en_cours")
    reponse: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    erreur: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    en_attente: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    evenements: Mapped[list] = mapped_column(JSON, default=list)
    cree_le: Mapped[datetime] = mapped_column(default=maintenant)
    modifie_le: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant)


class AppelOutilLigne(Base):
    __tablename__ = "appels_outils"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workflow_id: Mapped[Optional[str]] = mapped_column(String(100), index=True)
    run_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    fonction: Mapped[str] = mapped_column(String(100))
    arguments: Mapped[Any] = mapped_column(JSON)
    duree_ms: Mapped[float] = mapped_column(Float)
    statut: Mapped[str] = mapped_column(String(20))
    resultat: Mapped[str] = mapped_column(Text)
    cree_le: Mapped[datetime] = mapped_column(default=maintenant)


class Stockage:
    def __init__(self, url: str):
        moteur = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
        Base.metadata.create_all(moteur)
        self.session: sessionmaker[Session] = sessionmaker(moteur, expire_on_commit=False)

    def journaliser(self, entree: dict) -> None:
        with self.session.begin() as s:
            s.add(AppelOutilLigne(**entree))
