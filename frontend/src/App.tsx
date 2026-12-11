import { ReactFlowProvider } from "@xyflow/react";
import { useEffect } from "react";
import scenario from "./blocs/scenario-m2gl.json";
import { ApercuFichier } from "./components/ApercuFichier";
import { BarreHaut } from "./components/BarreHaut";
import { Canevas } from "./components/Canevas";
import { Discussion } from "./components/Discussion";
import { Historique } from "./components/Historique";
import { Inspecteur } from "./components/Inspecteur";
import { Palette } from "./components/Palette";
import { api } from "./lib/api";
import { useAtelier, type Onglet } from "./lib/store";
import type { Workflow } from "./lib/types";

const ONGLETS: { cle: Onglet; nom: string }[] = [
  { cle: "bloc", nom: "Bloc" },
  { cle: "discussion", nom: "Discussion" },
  { cle: "historique", nom: "Historique" },
];

export default function App() {
  const onglet = useAtelier((e) => e.onglet);
  const statutRun = useAtelier((e) => e.statutRun);
  const notifications = useAtelier((e) => e.notifications);
  const { charger, choisirOnglet } = useAtelier.getState();

  // Au démarrage : le scénario enregistré s'il existe, sinon le modèle livré avec l'application.
  useEffect(() => {
    api
      .lireWorkflow("wf-notes")
      .then((wf) => charger(wf))
      .catch(() => charger(scenario as Workflow, true));
  }, [charger]);

  return (
    <ReactFlowProvider>
      <div className="flex h-full flex-col">
        <BarreHaut />
        <div className="flex min-h-0 flex-1">
          <Palette />
          <main className="min-w-0 flex-1">
            <Canevas />
          </main>
          <aside className="flex w-[384px] shrink-0 flex-col border-l border-filet bg-surface">
            <nav className="flex gap-1 border-b border-filet px-3 pt-2" role="tablist">
              {ONGLETS.map((o) => (
                <button
                  key={o.cle}
                  type="button"
                  role="tab"
                  aria-selected={onglet === o.cle}
                  onClick={() => choisirOnglet(o.cle)}
                  className={`relative px-3 pb-2.5 pt-1.5 text-[13.5px] transition-colors ${
                    onglet === o.cle ? "font-medium text-encre" : "text-encre-2 hover:text-encre"
                  }`}
                >
                  {o.nom}
                  {o.cle === "discussion" && statutRun === "en_attente" && (
                    <span
                      className="ml-1.5 inline-block size-2 rounded-full bg-attente align-middle"
                      aria-label="validation attendue"
                    />
                  )}
                  {onglet === o.cle && <span className="absolute inset-x-2 bottom-0 h-[2px] rounded-full bg-action" />}
                </button>
              ))}
            </nav>
            <div className="min-h-0 flex-1">
              {onglet === "bloc" && <Inspecteur />}
              {onglet === "discussion" && <Discussion />}
              {onglet === "historique" && <Historique />}
            </div>
          </aside>
        </div>
      </div>

      <ApercuFichier />
      <div
        className="pointer-events-none fixed bottom-5 left-1/2 z-50 flex -translate-x-1/2 flex-col items-center gap-2"
        aria-live="polite"
      >
        {notifications.map((n) => (
          <div
            key={n.cle}
            className={`rounded-lg px-4 py-2.5 text-[13.5px] shadow-[0_6px_24px_-8px_rgb(24_32_43/0.35)] ${
              n.ton === "erreur"
                ? "bg-erreur text-white"
                : n.ton === "ok"
                  ? "bg-encre text-white"
                  : "bg-surface text-encre"
            }`}
          >
            {n.texte}
          </div>
        ))}
      </div>
    </ReactFlowProvider>
  );
}
