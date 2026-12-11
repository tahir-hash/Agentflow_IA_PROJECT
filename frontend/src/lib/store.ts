import {
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  type Connection,
  type EdgeChange,
  type NodeChange,
} from "@xyflow/react";
import { create } from "zustand";
import { CATALOGUE, TYPES_OUTILS } from "../blocs/catalogue";
import { api, ecouter, ErreurApi } from "./api";
import type {
  Bloc,
  ElementFil,
  ErreurBloc,
  Evenement,
  Lien,
  StatutBloc,
  StatutExecution,
  TypeBloc,
  Workflow,
} from "./types";

export type Onglet = "bloc" | "discussion" | "historique";
export interface Notification {
  cle: number;
  texte: string;
  ton: "neutre" | "ok" | "erreur";
}

interface Etat {
  workflowId: string;
  nom: string;
  blocs: Bloc[];
  liens: Lien[];
  selection: string | null;
  modifie: boolean;
  erreurs: ErreurBloc[] | null; // null = pas encore validé
  onglet: Onglet;
  notifications: Notification[];

  // Exécution
  runId: string | null;
  statutRun: StatutExecution | null;
  conversationId: string | null;
  fil: ElementFil[];
  statuts: Record<string, StatutBloc>;
  relecture: { date: string } | null;
  fermerFlux: (() => void) | null;

  // Canevas
  surChangementBlocs: (c: NodeChange<Bloc>[]) => void;
  surChangementLiens: (c: EdgeChange<Lien>[]) => void;
  surConnexion: (c: Connection) => void;
  connexionValide: (c: Connection | Lien) => boolean;
  ajouterBloc: (type: TypeBloc, position: { x: number; y: number }) => void;
  modifierDonnees: (id: string, patch: Record<string, unknown>) => void;
  supprimerBloc: (id: string) => void;
  selectionner: (id: string | null) => void;
  renommer: (nom: string) => void;
  choisirOnglet: (o: Onglet) => void;
  notifier: (texte: string, ton?: Notification["ton"]) => void;

  // Workflow
  charger: (wf: Workflow, modifie?: boolean) => void;
  versWorkflow: () => Workflow;
  enregistrer: () => Promise<boolean>;

  // Exécution
  envoyer: (message: string) => Promise<void>;
  decider: (approuve: boolean, motif: string, toutLeTour?: boolean) => Promise<void>;
  supprimerWorkflow: (id: string) => Promise<void>;
  fichiersProduits: string[];
  apercu: string | null;
  ouvrirApercu: (chemin: string | null) => void;
  nouvelleConversation: () => void;
  relire: (runId: string, date: string) => Promise<void>;
}

const cleLien = (l: { source: string; target: string; targetHandle?: string | null }) =>
  `l-${l.source}-${l.target}-${l.targetHandle ?? "in"}`;

let compteur = 0;
const nouvelleCle = () => `${Date.now().toString(36)}-${(compteur++).toString(36)}`;

/** Complète un workflow chargé : données par défaut, poignées, identifiants des liens. */
function normaliser(wf: Workflow): { blocs: Bloc[]; liens: Lien[] } {
  const types = new Map(wf.nodes.map((n) => [n.id, n.type]));
  const blocs: Bloc[] = wf.nodes.map((n) => ({
    id: n.id,
    type: n.type,
    position: n.position ?? { x: 0, y: 0 },
    data: { ...CATALOGUE[n.type].donnees(), ...n.data },
  }));
  const liens: Lien[] = wf.edges.map((e) => {
    const outil = TYPES_OUTILS.includes(types.get(e.source) as TypeBloc);
    const versAgent = types.get(e.target) === "agent";
    const targetHandle = e.targetHandle ?? (versAgent ? (outil ? "tools" : "in") : null);
    return {
      id: e.id ?? cleLien({ ...e, targetHandle }),
      source: e.source,
      target: e.target,
      sourceHandle: e.sourceHandle ?? null,
      targetHandle,
      className: outil ? "outil" : undefined,
    };
  });
  return { blocs, liens };
}

function statutsInitiaux(blocs: Bloc[]): Record<string, StatutBloc> {
  return Object.fromEntries(blocs.map((b) => [b.id, "repos" as StatutBloc]));
}

/** Applique un événement du moteur au fil de discussion et à l'état des blocs. Pure : sert aussi à la relecture. */
export function appliquerEvenement(
  e: Evenement,
  fil: ElementFil[],
  statuts: Record<string, StatutBloc>,
  blocs: Bloc[],
): { fil: ElementFil[]; statuts: Record<string, StatutBloc>; statutRun?: StatutExecution } {
  const agent = blocs.find((b) => b.type === "agent")?.id;
  const sortie = blocs.find((b) => b.type === "output")?.id;
  const s = { ...statuts };
  switch (e.type) {
    case "node_start":
      if (e.noeud === "modele" && agent) {
        for (const id of Object.keys(s)) if (s[id] === "actif") s[id] = "fait";
        s[agent] = "actif";
      }
      return { fil, statuts: s, statutRun: "en_cours" };
    case "tool_call":
      if (agent) s[agent] = "fait";
      if (e.bloc) s[e.bloc] = "actif";
      return {
        fil: [
          ...fil,
          { genre: "outil", cle: e.id, outil: e.outil, bloc: e.bloc, arguments: e.arguments, etat: "en_cours" },
        ],
        statuts: s,
      };
    case "tool_result": {
      const refuse = e.resultat.startsWith("Action refusée");
      const echec = e.statut === "error" || /^(Erreur|Refusé)/.test(e.resultat);
      if (e.bloc) s[e.bloc] = echec && !refuse ? "erreur" : "fait";
      return {
        fil: fil.map((el) =>
          el.genre === "outil" && el.cle === e.id
            ? { ...el, resultat: e.resultat, etat: refuse ? "refuse" : echec ? "erreur" : "ok" }
            : el,
        ),
        statuts: s,
      };
    }
    case "interrupt": {
      if (e.bloc) s[e.bloc] = "attente";
      const restants = e.restants ?? [e.tool_call_id];
      return {
        fil: [
          ...fil.map((el) =>
            el.genre === "outil" && restants.includes(el.cle) ? { ...el, etat: "attente" as const } : el,
          ),
          { genre: "validation", cle: e.id, outil: e.outil, bloc: e.bloc, arguments: e.arguments, restants },
        ],
        statuts: s,
        statutRun: "en_attente",
      };
    }
    case "validation_auto":
      if (e.bloc) s[e.bloc] = "actif";
      return {
        fil: [
          ...fil.map((el) =>
            el.genre === "outil" && el.cle === e.tool_call_id ? { ...el, etat: "en_cours" as const } : el,
          ),
          { genre: "auto", cle: e.id, outil: e.outil },
        ],
        statuts: s,
      };
    case "message":
      return { fil: [...fil, { genre: "agent", cle: nouvelleCle(), texte: e.contenu, final: false }], statuts: s };
    case "end": {
      for (const id of Object.keys(s)) if (s[id] === "actif" || s[id] === "attente") s[id] = "fait";
      if (sortie) s[sortie] = "fait";
      const dernier = fil[fil.length - 1];
      const suite =
        dernier?.genre === "agent" && dernier.texte === e.reponse
          ? [...fil.slice(0, -1), { ...dernier, final: true }]
          : e.reponse
            ? [...fil, { genre: "agent" as const, cle: nouvelleCle(), texte: e.reponse, final: true }]
            : fil;
      return { fil: suite, statuts: s, statutRun: "termine" };
    }
    case "erreur":
      for (const id of Object.keys(s)) if (s[id] === "actif") s[id] = "erreur";
      return {
        fil: [...fil, { genre: "erreur", cle: nouvelleCle(), texte: e.message }],
        statuts: s,
        statutRun: "erreur",
      };
  }
}

export const useAtelier = create<Etat>((set, get) => ({
  workflowId: "",
  nom: "",
  blocs: [],
  liens: [],
  selection: null,
  modifie: false,
  erreurs: null,
  onglet: "bloc",
  notifications: [],
  runId: null,
  statutRun: null,
  conversationId: null,
  fil: [],
  statuts: {},
  relecture: null,
  fermerFlux: null,

  surChangementBlocs: (changements) => {
    const structurel = changements.some((c) => c.type !== "select" && c.type !== "dimensions");
    set((e) => ({
      blocs: applyNodeChanges(changements, e.blocs),
      modifie: e.modifie || structurel,
      selection: changements.some((c) => c.type === "remove" && c.id === e.selection) ? null : e.selection,
    }));
  },
  surChangementLiens: (changements) =>
    set((e) => ({
      liens: applyEdgeChanges(changements, e.liens),
      modifie: e.modifie || changements.some((c) => c.type !== "select"),
    })),

  connexionValide: (c) => {
    const { blocs, liens } = get();
    const source = blocs.find((b) => b.id === c.source);
    const cible = blocs.find((b) => b.id === c.target);
    if (!source || !cible || source.id === cible.id) return false;
    const deja = liens.some(
      (l) => l.source === c.source && l.target === c.target && (l.targetHandle ?? null) === (c.targetHandle ?? null),
    );
    if (deja) return false;
    if (TYPES_OUTILS.includes(source.type as TypeBloc)) return cible.type === "agent" && c.targetHandle === "tools";
    if (source.type === "input") return cible.type === "agent" && c.targetHandle === "in";
    if (source.type === "agent") return cible.type === "output";
    return false;
  },
  surConnexion: (c) => {
    if (!get().connexionValide(c)) return;
    const source = get().blocs.find((b) => b.id === c.source);
    const outil = TYPES_OUTILS.includes(source?.type as TypeBloc);
    set((e) => ({
      liens: addEdge({ ...c, id: cleLien(c), className: outil ? "outil" : undefined }, e.liens),
      modifie: true,
      erreurs: null,
    }));
  },

  ajouterBloc: (type, position) => {
    const existants = new Set(get().blocs.map((b) => b.id));
    let n = 1;
    const prefixe = { input: "entree", agent: "agent", excel_tool: "excel", fs_tool: "fichiers", output: "sortie" }[
      type
    ];
    while (existants.has(n === 1 ? prefixe : `${prefixe}-${n}`)) n++;
    const id = n === 1 ? prefixe : `${prefixe}-${n}`;
    set((e) => ({
      blocs: [
        ...e.blocs.map((b) => ({ ...b, selected: false })),
        { id, type, position, data: CATALOGUE[type].donnees(), selected: true },
      ],
      statuts: { ...e.statuts, [id]: "repos" },
      selection: id,
      onglet: "bloc",
      modifie: true,
      erreurs: null,
    }));
  },
  modifierDonnees: (id, patch) =>
    set((e) => ({
      blocs: e.blocs.map((b) => (b.id === id ? { ...b, data: { ...b.data, ...patch } } : b)),
      modifie: true,
      erreurs: null,
    })),
  supprimerBloc: (id) =>
    set((e) => ({
      blocs: e.blocs.filter((b) => b.id !== id),
      liens: e.liens.filter((l) => l.source !== id && l.target !== id),
      selection: e.selection === id ? null : e.selection,
      modifie: true,
      erreurs: null,
    })),
  selectionner: (id) => set((e) => ({ selection: id, onglet: id ? "bloc" : e.onglet })),
  renommer: (nom) => set({ nom, modifie: true }),
  choisirOnglet: (onglet) => set({ onglet }),
  notifier: (texte, ton = "neutre") => {
    const cle = Date.now() + Math.random();
    set((e) => ({ notifications: [...e.notifications, { cle, texte, ton }] }));
    setTimeout(() => set((e) => ({ notifications: e.notifications.filter((n) => n.cle !== cle) })), 3800);
  },

  charger: (wf, modifie = false) => {
    get().fermerFlux?.();
    const { blocs, liens } = normaliser(wf);
    const accueil = blocs.find((b) => b.type === "input")?.data.welcome_message as string | undefined;
    set({
      workflowId: wf.id,
      nom: wf.name,
      blocs,
      liens,
      selection: null,
      modifie,
      erreurs: null,
      runId: null,
      statutRun: null,
      conversationId: null,
      fil: accueil ? [{ genre: "accueil", cle: "accueil", texte: accueil }] : [],
      statuts: statutsInitiaux(blocs),
      relecture: null,
      fermerFlux: null,
      fichiersProduits: [],
    });
  },
  versWorkflow: () => {
    const { workflowId, nom, blocs, liens } = get();
    return {
      id: workflowId,
      name: nom.trim() || "Sans titre",
      nodes: blocs.map((b) => ({
        id: b.id,
        type: b.type as TypeBloc,
        position: { x: Math.round(b.position.x), y: Math.round(b.position.y) },
        data: b.data,
      })),
      edges: liens.map((l) => ({
        id: l.id,
        source: l.source,
        target: l.target,
        sourceHandle: l.sourceHandle ?? null,
        targetHandle: l.targetHandle ?? null,
      })),
    };
  },
  enregistrer: async () => {
    try {
      const reponse = await api.enregistrer(get().versWorkflow());
      set({ modifie: false, erreurs: reponse.erreurs });
      return reponse.valide;
    } catch (err) {
      get().notifier(err instanceof ErreurApi ? err.message : "Enregistrement impossible.", "erreur");
      return false;
    }
  },

  envoyer: async (message) => {
    const etat = get();
    if (etat.statutRun === "en_cours" || etat.statutRun === "en_attente") return;
    const valide = await etat.enregistrer();
    if (!valide) {
      const n = get().erreurs?.length ?? 0;
      etat.notifier(
        n ? `Le workflow a ${n} problème${n > 1 ? "s" : ""} à corriger avant l'exécution.` : "Exécution impossible.",
        "erreur",
      );
      return;
    }
    etat.fermerFlux?.();
    const entree = get().blocs.find((b) => b.type === "input")?.id;
    const statuts = statutsInitiaux(get().blocs);
    if (entree) statuts[entree] = "fait";
    const filBase = get().relecture ? [] : get().fil;
    set({
      fil: [...filBase, { genre: "utilisateur", cle: nouvelleCle(), texte: message }],
      statuts,
      statutRun: "en_cours",
      relecture: null,
      onglet: "discussion",
      fichiersProduits: [],
    });
    try {
      const run = await api.lancer(get().workflowId, message, get().conversationId);
      const memoire = get().blocs.find((b) => b.type === "agent")?.data.memory;
      set({ runId: run.run_id, conversationId: memoire ? run.thread_id : null });
      const fermer = ecouter(run.run_id, (e) => {
        const r = appliquerEvenement(e, get().fil, get().statuts, get().blocs);
        set({ fil: r.fil, statuts: r.statuts, ...(r.statutRun ? { statutRun: r.statutRun } : {}) });
        if (e.type === "end" && get().runId === run.run_id)
          api
            .fichiers(run.run_id)
            .then((fichiersProduits) => set({ fichiersProduits }))
            .catch(() => undefined);
      });
      set({ fermerFlux: fermer });
    } catch (err) {
      set((e) => ({
        statutRun: "erreur",
        fil: [
          ...e.fil,
          { genre: "erreur", cle: nouvelleCle(), texte: err instanceof Error ? err.message : String(err) },
        ],
      }));
    }
  },
  decider: async (approuve, motif, toutLeTour = false) => {
    const { runId, fil } = get();
    if (!runId) return;
    const attente = [...fil].reverse().find((el) => el.genre === "validation" && !el.decision);
    if (!attente || attente.genre !== "validation") return;
    // L'appel validé reprend ; avec « tout autoriser », toutes les écritures restantes du tour aussi.
    const reprises = approuve ? (toutLeTour ? attente.restants : attente.restants.slice(0, 1)) : [];
    set({
      fil: fil.map((el) =>
        el.cle === attente.cle && el.genre === "validation"
          ? { ...el, decision: { approuve, motif, toutLeTour } }
          : el.genre === "outil" && reprises.includes(el.cle)
            ? { ...el, etat: "en_cours" as const }
            : el,
      ),
      statutRun: "en_cours",
    });
    try {
      await api.decider(runId, approuve, motif, toutLeTour);
    } catch (err) {
      set((e) => ({
        fil: e.fil.map((el) =>
          el.cle === attente.cle && el.genre === "validation" ? { ...el, decision: undefined } : el,
        ),
        statutRun: "en_attente",
      }));
      get().notifier(err instanceof Error ? err.message : "Décision non transmise.", "erreur");
    }
  },
  supprimerWorkflow: async (id) => {
    try {
      await api.supprimerWorkflow(id);
      if (get().workflowId === id) get().charger(workflowVierge(), false);
      get().notifier("Workflow supprimé.", "ok");
    } catch (err) {
      get().notifier(err instanceof Error ? err.message : "Suppression impossible.", "erreur");
    }
  },
  fichiersProduits: [],
  apercu: null,
  ouvrirApercu: (apercu) => set({ apercu }),
  nouvelleConversation: () => {
    get().fermerFlux?.();
    const blocs = get().blocs;
    const accueil = blocs.find((b) => b.type === "input")?.data.welcome_message as string | undefined;
    set({
      runId: null,
      statutRun: null,
      conversationId: null,
      fil: accueil ? [{ genre: "accueil", cle: "accueil", texte: accueil }] : [],
      statuts: statutsInitiaux(blocs),
      relecture: null,
      fermerFlux: null,
      fichiersProduits: [],
    });
  },
  relire: async (runId, date) => {
    try {
      const run = await api.execution(runId);
      let fil: ElementFil[] = [{ genre: "utilisateur", cle: "q", texte: run.message }];
      let statuts = statutsInitiaux(get().blocs);
      for (const e of run.evenements) {
        const r = appliquerEvenement(e, fil, statuts, get().blocs);
        fil = r.fil;
        statuts = r.statuts;
      }
      get().fermerFlux?.();
      const fichiersProduits = await api.fichiers(runId).catch(() => []);
      set({
        fil,
        statuts,
        relecture: { date },
        onglet: "discussion",
        fermerFlux: null,
        statutRun: run.statut,
        fichiersProduits,
      });
    } catch (err) {
      get().notifier(err instanceof Error ? err.message : "Exécution introuvable.", "erreur");
    }
  },
}));

export const nouvelId = () => `wf-${Date.now().toString(36)}`;

export const workflowVierge = (): Workflow => ({ id: nouvelId(), name: "Nouveau workflow", nodes: [], edges: [] });

if (import.meta.env.DEV) (window as unknown as { atelier: typeof useAtelier }).atelier = useAtelier;
