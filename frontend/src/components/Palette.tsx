import { useReactFlow } from "@xyflow/react";
import { CATALOGUE, ORDRE_PALETTE } from "../blocs/catalogue";
import { useAtelier } from "../lib/store";
import { FORMAT_GLISSER } from "./Canevas";

export function Palette() {
  const ajouterBloc = useAtelier((e) => e.ajouterBloc);
  const { screenToFlowPosition } = useReactFlow();

  // Clavier : Entrée ou Espace pose le bloc au centre du canevas.
  const poserAuCentre = (type: (typeof ORDRE_PALETTE)[number]) => {
    const canevas = document.querySelector(".react-flow")?.getBoundingClientRect();
    if (!canevas) return;
    const p = screenToFlowPosition({ x: canevas.left + canevas.width / 2, y: canevas.top + canevas.height / 2 });
    ajouterBloc(type, { x: p.x - 118, y: p.y - 40 });
  };

  return (
    <aside className="flex w-[216px] shrink-0 flex-col border-r border-filet bg-surface">
      <div className="px-4 pb-2 pt-4">
        <h2 className="text-[15px] font-semibold">Blocs</h2>
        <p className="mt-0.5 text-[12.5px] leading-snug text-encre-2">Glisse-les sur le canevas.</p>
      </div>
      <ul className="defile flex-1 space-y-1.5 overflow-y-auto px-3 pb-4">
        {ORDRE_PALETTE.map((type) => {
          const def = CATALOGUE[type];
          return (
            <li key={type}>
              <button
                type="button"
                draggable
                onDragStart={(e) => {
                  e.dataTransfer.setData(FORMAT_GLISSER, type);
                  e.dataTransfer.effectAllowed = "move";
                }}
                onClick={() => poserAuCentre(type)}
                className="flex w-full cursor-grab items-start gap-3 rounded-lg border border-transparent px-2.5 py-2.5 text-left transition-colors hover:border-filet hover:bg-papier/60 active:cursor-grabbing"
                title={`Ajouter le bloc ${def.nom}`}
              >
                <span
                  className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-md"
                  style={{ background: `color-mix(in srgb, ${def.couleur} 12%, white)`, color: def.couleur }}
                >
                  <def.Icone size={17} />
                </span>
                <span className="min-w-0">
                  <span className="block text-[14px] font-medium leading-tight">{def.nom}</span>
                  <span className="mt-0.5 block text-[12px] leading-snug text-encre-2">{def.role}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <div className="border-t border-filet px-4 py-3 text-[12px] leading-relaxed text-encre-2">
        Les outils se branchent sur la poignée <span className="font-medium text-encre">outils</span>, sous l'Agent.
      </div>
    </aside>
  );
}
