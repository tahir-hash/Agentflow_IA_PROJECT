import { BrainCircuit, FileSpreadsheet, FileText, FolderOpen, MessageSquare, type LucideIcon } from "lucide-react";
import type { TypeBloc } from "../lib/types";

export interface DefinitionBloc {
  type: TypeBloc;
  nom: string;
  role: string;
  couleur: string; // variable CSS du pigment
  Icone: LucideIcon;
  donnees: () => Record<string, unknown>;
}

export const CATALOGUE: Record<TypeBloc, DefinitionBloc> = {
  input: {
    type: "input",
    nom: "Entrée",
    role: "Reçoit le message de l'utilisateur",
    couleur: "var(--color-entree)",
    Icone: MessageSquare,
    donnees: () => ({ welcome_message: "" }),
  },
  agent: {
    type: "agent",
    nom: "Agent LLM",
    role: "Raisonne et choisit les outils",
    couleur: "var(--color-agent)",
    Icone: BrainCircuit,
    donnees: () => ({
      provider: "google_genai",
      model: "gemini-3.5-flash-lite",
      system_prompt: "Tu es un assistant utile. Tu travailles uniquement avec tes outils.",
      temperature: 0,
      max_iterations: 30,
      memory: true,
    }),
  },
  excel_tool: {
    type: "excel_tool",
    nom: "Excel",
    role: "Lit, calcule et écrit des classeurs",
    couleur: "var(--color-excel)",
    Icone: FileSpreadsheet,
    donnees: () => ({ root: "workspace/data", allow_write: true, human_review: true, max_lignes: 500 }),
  },
  fs_tool: {
    type: "fs_tool",
    nom: "Fichiers",
    role: "Liste, lit, écrit et déplace des fichiers",
    couleur: "var(--color-fichiers)",
    Icone: FolderOpen,
    donnees: () => ({
      root: "workspace",
      extensions: [".xlsx", ".csv", ".txt"],
      allow_write: true,
      allow_delete: false,
      human_review: true,
      max_octets_lecture: 20480,
    }),
  },
  output: {
    type: "output",
    nom: "Sortie",
    role: "Affiche la réponse finale",
    couleur: "var(--color-sortie)",
    Icone: FileText,
    donnees: () => ({ format: "markdown" }),
  },
};

export const ORDRE_PALETTE: TypeBloc[] = ["input", "agent", "excel_tool", "fs_tool", "output"];
export const TYPES_OUTILS: TypeBloc[] = ["excel_tool", "fs_tool"];

/** Le nom de chaque fonction d'outil, tel qu'un utilisateur le comprend. */
export const NOMS_FONCTIONS: Record<string, string> = {
  excel_lister_feuilles: "Lister les feuilles",
  excel_lire_plage: "Lire des cellules",
  excel_calculer: "Calculer",
  excel_ecrire_calcul: "Calculer et écrire un tableau",
  excel_ecrire_cellules: "Écrire des cellules",
  excel_ajouter_feuille: "Ajouter une feuille",
  excel_creer_classeur: "Créer un classeur",
  fs_lister: "Lister un dossier",
  fs_lire_texte: "Lire un fichier texte",
  fs_ecrire_texte: "Écrire un fichier texte",
  fs_creer_dossier: "Créer un dossier",
  fs_deplacer: "Déplacer un fichier",
  fs_supprimer: "Supprimer un fichier",
};

export const nomFonction = (outil: string) => NOMS_FONCTIONS[outil] ?? outil;
export const couleurFonction = (outil: string) =>
  outil.startsWith("excel_")
    ? "var(--color-excel)"
    : outil.startsWith("fs_")
      ? "var(--color-fichiers)"
      : "var(--color-agent)";

/** Les modèles Gemini proposés, avec leur nom commercial. */
export const MODELES_GEMINI: { id: string; nom: string }[] = [
  { id: "gemini-3.8-flash", nom: "Gemini 3.8 Flash" },
  { id: "gemini-3.6-flash", nom: "Gemini 3.6 Flash" },
  { id: "gemini-3.5-flash-lite", nom: "Gemini 3.5 Flash-Lite" },
  { id: "gemini-3.1-flash-lite", nom: "Gemini 3.1 Flash-Lite" },
  { id: "gemini-3.1-pro-preview", nom: "Gemini 3.1 Pro" },
  { id: "gemini-3-flash-preview", nom: "Gemini 3 Flash" },
  { id: "gemini-omni-1.2-flash", nom: "Gemini Omni Flash 1.2" },
  { id: "gemini-omni-1.1-flash", nom: "Gemini Omni Flash 1.1" },
];

export const nomModele = (id: string) => MODELES_GEMINI.find((m) => m.id === id)?.nom ?? id;
