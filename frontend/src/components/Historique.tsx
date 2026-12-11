import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { nomFonction, couleurFonction } from "../blocs/catalogue";
import { api } from "../lib/api";
import { useAtelier } from "../lib/store";
import { ListeFichiers } from "./ListeFichiers";
import type { AppelJournal, ResumeExecution } from "../lib/types";

const STATUTS = {
  termine: ["Terminé", "var(--color-ok)"],
  en_attente: ["En attente", "var(--color-attente)"],
  en_cours: ["En cours", "var(--color-agent)"],
  erreur: ["Erreur", "var(--color-erreur)"],
} as const;

const STATUTS_APPEL = {
  ok: ["Réussi", "var(--color-ok)"],
  erreur: ["Erreur", "var(--color-erreur)"],
  refuse: ["Refusé", "var(--color-attente)"],
} as const;

const enDate = (iso: string) => new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
const dateLisible = (iso: string) =>
  enDate(iso).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const heure = (iso: string) =>
  enDate(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const duree = (ms: number) =>
  ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} s`;

export function Historique() {
  const workflowId = useAtelier((e) => e.workflowId);
  const statutRun = useAtelier((e) => e.statutRun);
  const [executions, setExecutions] = useState<ResumeExecution[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [detail, setDetail] = useState<ResumeExecution | null>(null);

  useEffect(() => {
    if (!workflowId) return;
    api
      .historique(workflowId)
      .then((x) => {
        setExecutions(x);
        setErreur(null);
      })
      .catch((e) => {
        setExecutions([]);
        setErreur(e.status === 404 ? null : e.message);
      });
  }, [workflowId, statutRun]);

  useEffect(() => setDetail(null), [workflowId]);

  if (detail) return <DetailExecution execution={detail} retour={() => setDetail(null)} />;

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-filet px-5 py-3">
        <div className="text-[15px] font-semibold leading-tight">Historique</div>
        <div className="text-[12.5px] text-encre-2">
          Les exécutions de ce workflow, de la plus récente à la plus ancienne.
        </div>
      </div>
      <div className="defile flex-1 overflow-y-auto">
        {erreur && <div className="m-5 rounded-lg bg-erreur-clair px-3 py-2.5 text-[13px] text-erreur">{erreur}</div>}
        {executions?.length === 0 && (
          <div className="px-8 py-10 text-center text-[13.5px] leading-relaxed text-encre-2">
            Aucune exécution pour l'instant. Lance l'agent depuis l'onglet Discussion : chaque exécution apparaîtra ici.
          </div>
        )}
        <ul>
          {executions?.map((x) => {
            const [libelle, couleur] = STATUTS[x.statut];
            return (
              <li key={x.run_id} className="border-b border-filet">
                <button
                  type="button"
                  onClick={() => setDetail(x)}
                  className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-papier/70"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 text-[12.5px]">
                      <span className="text-encre-2">{dateLisible(x.cree_le)}</span>
                      <span className="flex items-center gap-1" style={{ color: couleur }}>
                        <span className="size-1.5 rounded-full" style={{ background: couleur }} />
                        {libelle}
                      </span>
                      <span className="ml-auto text-encre-3">
                        {x.nb_appels} appel{x.nb_appels > 1 ? "s" : ""} d'outils
                      </span>
                    </div>
                    <div className="mt-1 line-clamp-2 text-[13.5px] leading-snug">{x.message}</div>
                  </div>
                  <ChevronRight size={15} className="shrink-0 text-encre-3" />
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

function DetailExecution({ execution, retour }: { execution: ResumeExecution; retour: () => void }) {
  const { relire } = useAtelier.getState();
  const [journal, setJournal] = useState<AppelJournal[] | null>(null);
  const [fichiers, setFichiers] = useState<string[]>([]);
  const [ouvert, setOuvert] = useState<number | null>(null);
  const [libelle, couleur] = STATUTS[execution.statut];
  const total = journal?.reduce((t, a) => t + a.duree_ms, 0) ?? 0;

  useEffect(() => {
    api
      .journal(execution.run_id)
      .then(setJournal)
      .catch(() => setJournal([]));
    api
      .fichiers(execution.run_id)
      .then(setFichiers)
      .catch(() => setFichiers([]));
  }, [execution.run_id]);

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-filet px-3 py-2">
        <button
          type="button"
          onClick={retour}
          className="flex items-center gap-1 rounded-md px-2 py-1 text-[13px] text-encre-2 hover:bg-papier hover:text-encre"
        >
          <ChevronLeft size={15} /> Toutes les exécutions
        </button>
      </div>
      <div className="defile flex-1 overflow-y-auto">
        <div className="border-b border-filet px-5 py-4">
          <div className="flex items-center gap-2 text-[12.5px]">
            <span className="text-encre-2">{dateLisible(execution.cree_le)}</span>
            <span className="flex items-center gap-1" style={{ color: couleur }}>
              <span className="size-1.5 rounded-full" style={{ background: couleur }} />
              {libelle}
            </span>
          </div>
          <p className="mt-1.5 text-[14px] leading-snug">{execution.message}</p>
          <button
            type="button"
            onClick={() => relire(execution.run_id, dateLisible(execution.cree_le))}
            className="mt-3 rounded-md border border-filet bg-white px-3 py-1.5 text-[13px] font-medium hover:border-encre-3"
          >
            Relire dans la discussion
          </button>
        </div>

        {fichiers.length > 0 && (
          <section className="border-b border-filet px-5 py-4">
            <h3 className="text-[13.5px] font-semibold">Fichiers produits</h3>
            <ListeFichiers fichiers={fichiers} />
          </section>
        )}

        <section className="px-5 py-4">
          <h3 className="text-[13.5px] font-semibold">Journal des appels d'outils</h3>
          <p className="mt-0.5 text-[12px] leading-snug text-encre-2">
            Chaque appel est enregistré : fonction, arguments, durée, statut et résultat.
            {journal &&
              journal.length > 0 &&
              ` ${journal.length} appel${journal.length > 1 ? "s" : ""}, ${duree(total)} passées dans les outils.`}
          </p>
          {journal?.length === 0 && <p className="mt-3 text-[13px] text-encre-2">Aucun appel d'outil.</p>}
          <ol className="mt-3 space-y-1">
            {journal?.map((a, i) => {
              const [etat, teinte] = STATUTS_APPEL[a.statut] ?? STATUTS_APPEL.ok;
              const deplie = ouvert === i;
              return (
                <li key={i} className="rounded-md border border-filet bg-white">
                  <button
                    type="button"
                    onClick={() => setOuvert(deplie ? null : i)}
                    aria-expanded={deplie}
                    className="grid w-full grid-cols-[62px_1fr_auto_auto] items-center gap-2.5 px-2.5 py-2 text-left text-[12.5px]"
                  >
                    <span className="text-[12px] tabular-nums text-encre-3">{heure(a.cree_le)}</span>
                    <span className="flex min-w-0 items-center gap-2">
                      <span
                        className="h-3.5 w-[3px] shrink-0 rounded-full"
                        style={{ background: couleurFonction(a.fonction) }}
                      />
                      <span className="truncate font-medium">{nomFonction(a.fonction)}</span>
                    </span>
                    <span className="tabular-nums text-encre-2">{duree(a.duree_ms)}</span>
                    <span className="w-[54px] text-right font-medium" style={{ color: teinte }}>
                      {etat}
                    </span>
                  </button>
                  {deplie && (
                    <div className="space-y-2 border-t border-filet px-2.5 py-2.5">
                      <div className="font-mono text-[11px] text-encre-3">{a.fonction}</div>
                      <pre className="defile max-h-40 overflow-auto rounded bg-papier px-2.5 py-2 font-mono text-[11.5px] leading-relaxed">
                        {JSON.stringify(a.arguments, null, 2)}
                      </pre>
                      <pre className="defile max-h-48 overflow-auto whitespace-pre-wrap rounded bg-papier px-2.5 py-2 font-mono text-[11.5px] leading-relaxed">
                        {a.resultat}
                      </pre>
                    </div>
                  )}
                </li>
              );
            })}
          </ol>
        </section>
      </div>
    </div>
  );
}
