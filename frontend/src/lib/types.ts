import type { Edge, Node } from "@xyflow/react";

export type TypeBloc = "input" | "agent" | "excel_tool" | "fs_tool" | "output";

export interface DonneesEntree {
  welcome_message: string;
}
export interface DonneesAgent {
  provider: "google_genai" | "groq" | "ollama" | null;
  model: string;
  system_prompt: string;
  temperature: number;
  max_iterations: number;
  memory: boolean;
}
export interface DonneesExcel {
  root: string;
  allow_write: boolean;
  human_review: boolean;
  max_lignes: number;
}
export interface DonneesFichiers {
  root: string;
  extensions: string[];
  allow_write: boolean;
  allow_delete: boolean;
  human_review: boolean;
  max_octets_lecture: number;
}
export interface DonneesSortie {
  format: "text" | "markdown";
}

export type DonneesBloc = DonneesEntree | DonneesAgent | DonneesExcel | DonneesFichiers | DonneesSortie;
export type Bloc = Node<Record<string, unknown>, TypeBloc>;
export type Lien = Edge;

/** Le contrat JSON partagé avec le back-end (format React Flow). */
export interface Workflow {
  id: string;
  name: string;
  nodes: { id: string; type: TypeBloc; position: { x: number; y: number }; data: Record<string, unknown> }[];
  edges: {
    id?: string | null;
    source: string;
    target: string;
    sourceHandle?: string | null;
    targetHandle?: string | null;
  }[];
}

export interface ErreurBloc {
  noeud_id: string | null;
  message: string;
}

export interface ReponseWorkflow {
  id: string;
  name: string;
  valide: boolean;
  erreurs: ErreurBloc[];
}

export type StatutExecution = "en_cours" | "en_attente" | "termine" | "erreur";

export interface Execution {
  run_id: string;
  workflow_id: string;
  thread_id: string;
  message: string;
  statut: StatutExecution;
  reponse: string | null;
  en_attente: Record<string, unknown> | null;
  erreur: string | null;
  evenements: Evenement[];
}

export interface ResumeExecution {
  run_id: string;
  message: string;
  statut: StatutExecution;
  reponse: string | null;
  nb_appels: number;
  cree_le: string;
}

export type Evenement =
  | { type: "node_start"; noeud: string; bloc: string | null }
  | { type: "tool_call"; id: string; outil: string; bloc: string | null; arguments: Record<string, unknown> }
  | { type: "tool_result"; id: string; outil: string; bloc: string | null; statut: string; resultat: string }
  | {
      type: "interrupt" | "validation_auto";
      id: string;
      tool_call_id: string;
      outil: string;
      bloc: string | null;
      arguments: Record<string, unknown>;
      question: string;
      tour?: string;
      restants?: string[];
    }
  | { type: "message"; bloc: string | null; contenu: string }
  | { type: "end"; reponse: string }
  | { type: "erreur"; message: string };

export type StatutBloc = "repos" | "actif" | "attente" | "fait" | "erreur";

export type ElementFil =
  | { genre: "accueil"; cle: string; texte: string }
  | { genre: "utilisateur"; cle: string; texte: string }
  | { genre: "agent"; cle: string; texte: string; final: boolean }
  | {
      genre: "outil";
      cle: string;
      outil: string;
      bloc: string | null;
      arguments: Record<string, unknown>;
      resultat?: string;
      etat: "en_cours" | "attente" | "ok" | "erreur" | "refuse";
    }
  | {
      genre: "validation";
      cle: string;
      outil: string;
      bloc: string | null;
      arguments: Record<string, unknown>;
      restants: string[];
      decision?: { approuve: boolean; motif: string; toutLeTour: boolean };
    }
  | { genre: "auto"; cle: string; outil: string }
  | { genre: "erreur"; cle: string; texte: string };

export interface AppelJournal {
  fonction: string;
  arguments: Record<string, unknown>;
  duree_ms: number;
  statut: "ok" | "erreur" | "refuse";
  resultat: string;
  cree_le: string;
}

export type Apercu =
  | { chemin: string; type: "excel"; feuilles: { nom: string; lignes: unknown[][]; tronque: boolean }[] }
  | { chemin: string; type: "texte"; texte: string; tronque: boolean };
