import { Check, ChevronDown, FlaskConical, Plus, Trash } from "lucide-react";
import { useEffect, useRef, useState } from "react";

interface Props {
  liste: { id: string; name: string }[];
  courant: string;
  nom: string;
  ouvrir: (id: string) => void;
  nouveau: () => void;
  scenario: () => void;
  supprimer: (id: string, nom: string) => void;
}

/** Choisir, créer ou supprimer un workflow. « Nouveau workflow » est toujours en tête. */
export function MenuWorkflows({ liste, courant, nom, ouvrir, nouveau, scenario, supprimer }: Props) {
  const [ouvert, setOuvert] = useState(false);
  const zone = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ouvert) return;
    const dehors = (e: MouseEvent) => !zone.current?.contains(e.target as Node) && setOuvert(false);
    const echap = (e: KeyboardEvent) => e.key === "Escape" && setOuvert(false);
    document.addEventListener("mousedown", dehors);
    document.addEventListener("keydown", echap);
    return () => {
      document.removeEventListener("mousedown", dehors);
      document.removeEventListener("keydown", echap);
    };
  }, [ouvert]);

  const choisir = (action: () => void) => {
    setOuvert(false);
    action();
  };
  const enregistre = liste.some((w) => w.id === courant);

  return (
    <div ref={zone} className="relative">
      <button
        type="button"
        onClick={() => setOuvert(!ouvert)}
        aria-haspopup="menu"
        aria-expanded={ouvert}
        className="flex max-w-[220px] items-center gap-2 rounded-md border border-filet bg-white px-2.5 py-1 text-[13px] text-encre-2 hover:border-encre-3"
      >
        <span className="truncate">{enregistre ? nom : "Non enregistré"}</span>
        <ChevronDown size={14} className={`shrink-0 transition-transform ${ouvert ? "rotate-180" : ""}`} />
      </button>

      {ouvert && (
        <div
          role="menu"
          className="absolute left-0 top-[calc(100%+6px)] z-30 w-[300px] overflow-hidden rounded-lg border border-filet bg-surface py-1.5 shadow-[0_16px_40px_-16px_rgb(24_32_43/0.4)]"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => choisir(nouveau)}
            className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13.5px] font-medium text-action hover:bg-action-clair"
          >
            <Plus size={15} /> Nouveau workflow
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => choisir(scenario)}
            className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13.5px] hover:bg-papier"
          >
            <FlaskConical size={15} className="text-encre-2" /> Scénario de démonstration M2GL
          </button>

          <div className="mx-3 my-1.5 border-t border-filet" />
          <div className="px-3 pb-1 pt-0.5 text-[12px] text-encre-3">Workflows enregistrés</div>
          {liste.length === 0 && <div className="px-3 py-2 text-[13px] text-encre-2">Aucun pour l'instant.</div>}
          <ul className="defile max-h-[300px] overflow-y-auto">
            {liste.map((w) => (
              <li key={w.id} className="group flex items-center hover:bg-papier">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => choisir(() => ouvrir(w.id))}
                  className="flex min-w-0 flex-1 items-center gap-2.5 py-2 pl-3 text-left text-[13.5px]"
                >
                  <span className="w-[15px] shrink-0">
                    {w.id === courant && <Check size={15} className="text-action" />}
                  </span>
                  <span className="truncate">{w.name}</span>
                </button>
                <button
                  type="button"
                  onClick={() => choisir(() => supprimer(w.id, w.name))}
                  className="mr-1.5 grid size-7 shrink-0 place-items-center rounded-md text-encre-3 opacity-60 hover:bg-erreur-clair hover:text-erreur hover:opacity-100 group-hover:opacity-100 focus-visible:opacity-100"
                  aria-label={`Supprimer le workflow ${w.name}`}
                  title="Supprimer ce workflow"
                >
                  <Trash size={14} />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
