import { CircleCheck, Download, Play, Save, Trash, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import scenario from "../blocs/scenario-m2gl.json";
import { api } from "../lib/api";
import { useAtelier, workflowVierge } from "../lib/store";
import type { Workflow } from "../lib/types";
import { MenuWorkflows } from "./MenuWorkflows";

export function BarreHaut() {
  const nom = useAtelier((e) => e.nom);
  const workflowId = useAtelier((e) => e.workflowId);
  const modifie = useAtelier((e) => e.modifie);
  const { renommer, enregistrer, charger, versWorkflow, notifier, choisirOnglet, selectionner, supprimerWorkflow } =
    useAtelier.getState();
  const [liste, setListe] = useState<{ id: string; name: string }[]>([]);
  const fichier = useRef<HTMLInputElement>(null);

  const rafraichir = () =>
    api
      .listerWorkflows()
      .then(setListe)
      .catch(() => setListe([]));
  useEffect(() => {
    rafraichir();
  }, [workflowId]);

  const confirmerAbandon = () =>
    !useAtelier.getState().modifie || window.confirm("Abandonner les modifications non enregistrées ?");

  const valider = async () => {
    const ok = await enregistrer();
    rafraichir();
    const erreurs = useAtelier.getState().erreurs ?? [];
    if (ok) notifier("Le workflow est valide et enregistré.", "ok");
    else if (erreurs.length) {
      notifier(
        `${erreurs.length} problème${erreurs.length > 1 ? "s" : ""} à corriger, signalé${erreurs.length > 1 ? "s" : ""} sur les blocs.`,
        "erreur",
      );
      const premier = erreurs.find((e) => e.noeud_id)?.noeud_id;
      if (premier) selectionner(premier);
    }
  };

  const sauver = async () => {
    const ok = await enregistrer();
    rafraichir();
    if (useAtelier.getState().modifie) return;
    notifier(
      ok ? "Workflow enregistré." : "Workflow enregistré, mais il reste des problèmes à corriger.",
      ok ? "ok" : "neutre",
    );
  };

  useEffect(() => {
    const raccourci = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void sauver();
      }
    };
    window.addEventListener("keydown", raccourci);
    return () => window.removeEventListener("keydown", raccourci);
  });

  const ouvrir = async (id: string) => {
    if (id === workflowId || !confirmerAbandon()) return;
    try {
      charger(await api.lireWorkflow(id));
    } catch (e) {
      notifier(e instanceof Error ? e.message : "Chargement impossible.", "erreur");
    }
  };

  const supprimer = async (id: string, nomWf: string) => {
    if (
      !window.confirm(
        `Supprimer le workflow « ${nomWf} » et son historique d'exécutions ? Cette action est définitive.`,
      )
    )
      return;
    await supprimerWorkflow(id);
    rafraichir();
  };

  const exporter = () => {
    const wf = versWorkflow();
    const url = URL.createObjectURL(new Blob([JSON.stringify(wf, null, 2)], { type: "application/json" }));
    const lien = Object.assign(document.createElement("a"), { href: url, download: `${wf.id}.json` });
    lien.click();
    URL.revokeObjectURL(url);
    notifier(`Workflow exporté dans ${wf.id}.json.`, "ok");
  };

  const importer = async (f: File) => {
    try {
      const wf = JSON.parse(await f.text()) as Workflow;
      if (!wf.id || !Array.isArray(wf.nodes) || !Array.isArray(wf.edges)) throw new Error();
      if (!confirmerAbandon()) return;
      charger(wf, true);
      notifier(`« ${wf.name} » importé. Enregistre-le pour le garder.`, "ok");
    } catch {
      notifier("Ce fichier n'est pas un workflow AgentFlow (il faut id, nodes et edges).", "erreur");
    }
  };

  const enregistre = liste.some((w) => w.id === workflowId);

  return (
    <header className="flex h-[58px] shrink-0 items-center gap-4 border-b border-filet bg-surface px-4">
      <div className="flex items-center gap-2.5 pr-2">
        <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden>
          <rect width="32" height="32" rx="8" fill="var(--color-action)" />
          <circle cx="10" cy="11" r="3.5" fill="#F8F9FB" />
          <circle cx="22" cy="21" r="3.5" fill="#F8F9FB" />
          <path d="M10 11 C 18 11, 14 21, 22 21" stroke="#F8F9FB" strokeWidth="2" fill="none" />
        </svg>
        <span className="text-[16px] font-[680] tracking-[-0.01em]">AgentFlow</span>
      </div>

      <div className="h-6 w-px bg-filet" />

      <div className="flex min-w-0 items-center gap-2">
        <input
          value={nom}
          onChange={(e) => renommer(e.target.value)}
          className="w-[230px] min-w-0 rounded-md border border-transparent bg-transparent px-2 py-1 text-[14.5px] font-medium outline-none hover:border-filet focus:border-action focus:bg-white"
          aria-label="Nom du workflow"
        />
        <MenuWorkflows
          liste={liste}
          courant={workflowId}
          nom={nom}
          ouvrir={ouvrir}
          nouveau={() => confirmerAbandon() && charger(workflowVierge(), true)}
          scenario={() => confirmerAbandon() && charger(scenario as Workflow, true)}
          supprimer={supprimer}
        />
        <span className={`whitespace-nowrap text-[12.5px] ${modifie ? "text-attente" : "text-encre-3"}`}>
          {modifie ? "Modifications non enregistrées" : "Enregistré"}
        </span>
      </div>

      <div className="ml-auto flex items-center gap-1">
        <Bouton onClick={() => fichier.current?.click()} icone={<Upload size={15} />}>
          Importer
        </Bouton>
        <Bouton onClick={exporter} icone={<Download size={15} />}>
          Exporter
        </Bouton>
        <div className="mx-1.5 h-6 w-px bg-filet" />
        <Bouton onClick={valider} icone={<CircleCheck size={15} />}>
          Valider
        </Bouton>
        <Bouton onClick={sauver} icone={<Save size={15} />}>
          Enregistrer
        </Bouton>
        <Bouton
          onClick={() => supprimer(workflowId, nom)}
          icone={<Trash size={15} />}
          desactive={!enregistre}
          titre={enregistre ? "Supprimer ce workflow" : "Ce workflow n'est pas encore enregistré"}
        >
          Supprimer
        </Bouton>
        <button
          type="button"
          onClick={() => choisirOnglet("discussion")}
          className="ml-1.5 flex items-center gap-1.5 rounded-md bg-action px-3.5 py-[7px] text-[13.5px] font-medium text-white hover:bg-action/90"
        >
          <Play size={14} fill="currentColor" /> Exécuter
        </button>
        <input
          ref={fichier}
          type="file"
          accept="application/json,.json"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void importer(f);
            e.target.value = "";
          }}
        />
      </div>
    </header>
  );
}

function Bouton({
  onClick,
  icone,
  children,
  desactive = false,
  titre,
}: {
  onClick: () => void;
  icone: React.ReactNode;
  children: React.ReactNode;
  desactive?: boolean;
  titre?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={desactive}
      title={titre}
      className="flex items-center gap-1.5 rounded-md px-2.5 py-[7px] text-[13.5px] text-encre-2 hover:bg-papier hover:text-encre disabled:pointer-events-none disabled:opacity-40"
    >
      {icone}
      {children}
    </button>
  );
}
