import type { Apercu, AppelJournal, Evenement, Execution, ResumeExecution, ReponseWorkflow, Workflow } from "./types";

const BASE = "/api";

export class ErreurApi extends Error {
  constructor(
    message: string,
    public statut: number,
    public detail: unknown,
  ) {
    super(message);
  }
}

async function requete<T>(chemin: string, options: RequestInit = {}): Promise<T> {
  let reponse: Response;
  try {
    reponse = await fetch(BASE + chemin, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers ?? {}) },
    });
  } catch {
    throw new ErreurApi("Le serveur ne répond pas. Lance l'API avec « uvicorn app.api:app ».", 0, null);
  }
  const corps = await reponse.json().catch(() => null);
  if (!reponse.ok) {
    const detail = corps?.detail;
    const message = typeof detail === "string" ? detail : (detail?.message ?? `Erreur ${reponse.status}`);
    throw new ErreurApi(message, reponse.status, detail);
  }
  return corps as T;
}

export const api = {
  listerWorkflows: () => requete<{ id: string; name: string; modifie_le: string }[]>("/workflows"),
  lireWorkflow: (id: string) => requete<Workflow>(`/workflows/${encodeURIComponent(id)}`),
  enregistrer: (wf: Workflow) =>
    requete<ReponseWorkflow>(`/workflows/${encodeURIComponent(wf.id)}`, {
      method: "PUT",
      body: JSON.stringify(wf),
    }),
  supprimerWorkflow: (id: string) => requete<null>(`/workflows/${encodeURIComponent(id)}`, { method: "DELETE" }),
  dossiers: () => requete<string[]>("/dossiers"),
  lancer: (id: string, message: string, conversationId: string | null) =>
    requete<Execution>(`/workflows/${encodeURIComponent(id)}/runs`, {
      method: "POST",
      body: JSON.stringify({ message, conversation_id: conversationId }),
    }),
  decider: (runId: string, approuve: boolean, motif: string, toutLeTour = false) =>
    requete<Execution>(`/runs/${runId}/decision`, {
      method: "POST",
      body: JSON.stringify({ approuve, motif, tout_le_tour: toutLeTour }),
    }),
  journal: (runId: string) => requete<AppelJournal[]>(`/runs/${runId}/appels`),
  fichiers: (runId: string) => requete<string[]>(`/runs/${runId}/fichiers`),
  apercu: (chemin: string) => requete<Apercu>(`/fichiers/apercu?chemin=${encodeURIComponent(chemin)}`),
  historique: (id: string) => requete<ResumeExecution[]>(`/workflows/${encodeURIComponent(id)}/runs`),
  execution: (runId: string) => requete<Execution>(`/runs/${runId}`),
};

export const urlTelechargement = (chemin: string) =>
  `${BASE}/fichiers/telecharger?chemin=${encodeURIComponent(chemin)}`;

const TYPES_EVENEMENTS: Evenement["type"][] = [
  "node_start",
  "tool_call",
  "tool_result",
  "interrupt",
  "validation_auto",
  "message",
  "end",
  "erreur",
];

/** S'abonne au flux SSE d'une exécution. Renvoie la fonction qui ferme le flux. */
export function ecouter(runId: string, surEvenement: (e: Evenement) => void): () => void {
  const source = new EventSource(`${BASE}/runs/${runId}/events`);
  for (const type of TYPES_EVENEMENTS) {
    source.addEventListener(type, (message) => {
      const evenement = JSON.parse((message as MessageEvent).data) as Evenement;
      surEvenement(evenement);
      if (type === "end" || type === "erreur") source.close();
    });
  }
  return () => source.close();
}
