import { useShallow } from "zustand/react/shallow";
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  useReactFlow,
  type NodeTypes,
} from "@xyflow/react";
import { useEffect, useMemo, type DragEvent } from "react";
import { BlocNoeud } from "../blocs/BlocNoeud";
import { CATALOGUE } from "../blocs/catalogue";
import { useAtelier } from "../lib/store";
import type { TypeBloc } from "../lib/types";

const TYPES_NOEUDS: NodeTypes = {
  input: BlocNoeud,
  agent: BlocNoeud,
  excel_tool: BlocNoeud,
  fs_tool: BlocNoeud,
  output: BlocNoeud,
};

export const FORMAT_GLISSER = "application/x-agentflow-bloc";

export function Canevas() {
  const blocs = useAtelier((e) => e.blocs);
  const liens = useAtelier((e) => e.liens);
  const statuts = useAtelier((e) => e.statuts);
  const erreursGlobales = useAtelier(useShallow((e) => e.erreurs?.filter((x) => !x.noeud_id) ?? []));
  const { surChangementBlocs, surChangementLiens, surConnexion, connexionValide, ajouterBloc, selectionner } =
    useAtelier.getState();
  const workflowId = useAtelier((e) => e.workflowId);
  const { screenToFlowPosition, fitView, setViewport } = useReactFlow();

  // À chaque workflow ouvert, on recadre la vue ; un canevas vide revient au zoom normal.
  useEffect(() => {
    const vide = useAtelier.getState().blocs.length === 0;
    const minuteur = setTimeout(() => {
      if (vide) setViewport({ x: 0, y: 0, zoom: 1 });
      else fitView({ padding: 0.12, maxZoom: 1 });
    }, 30);
    return () => clearTimeout(minuteur);
  }, [workflowId, fitView, setViewport]);

  // Un lien s'anime quand l'un de ses deux blocs travaille : on voit le flux passer.
  const liensAffiches = useMemo(() => {
    const types = new Map(blocs.map((b) => [b.id, b.type as TypeBloc]));
    return liens.map((l) => {
      const actif =
        ["actif", "attente"].includes(statuts[l.source]) || ["actif", "attente"].includes(statuts[l.target]);
      const pigment = CATALOGUE[types.get(l.source) ?? "agent"].couleur;
      return {
        ...l,
        animated: actif,
        className: [l.className, actif ? "actif" : ""].filter(Boolean).join(" "),
        style: actif ? ({ "--couleur-flux": pigment } as React.CSSProperties) : undefined,
      };
    });
  }, [liens, statuts, blocs]);

  const deposer = (evenement: DragEvent) => {
    evenement.preventDefault();
    const type = evenement.dataTransfer.getData(FORMAT_GLISSER) as TypeBloc;
    if (!type || !CATALOGUE[type]) return;
    const position = screenToFlowPosition({ x: evenement.clientX, y: evenement.clientY });
    ajouterBloc(type, { x: position.x - 118, y: position.y - 40 });
  };

  return (
    <div className="relative h-full" onDragOver={(e) => e.preventDefault()} onDrop={deposer}>
      <ReactFlow
        nodes={blocs}
        edges={liensAffiches}
        nodeTypes={TYPES_NOEUDS}
        onNodesChange={surChangementBlocs}
        onEdgesChange={surChangementLiens}
        onConnect={surConnexion}
        isValidConnection={connexionValide}
        onNodeClick={(_, bloc) => selectionner(bloc.id)}
        onPaneClick={() => selectionner(null)}
        fitView
        fitViewOptions={{ padding: 0.12, maxZoom: 1 }}
        minZoom={0.3}
        maxZoom={1.6}
        deleteKeyCode={["Backspace", "Delete"]}
      >
        <Background variant={BackgroundVariant.Dots} gap={22} size={1.6} color="var(--color-trame)" />
        <Controls showInteractive={false} position="bottom-left" />
        <MiniMap
          position="bottom-right"
          pannable
          zoomable
          nodeBorderRadius={6}
          nodeColor={(n) => CATALOGUE[n.type as TypeBloc]?.couleur ?? "#999"}
          maskColor="rgb(236 239 243 / 0.7)"
        />
      </ReactFlow>

      {blocs.length === 0 && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center">
          <div className="max-w-[340px] text-center">
            <div className="text-[17px] font-semibold">Ton canevas est vide</div>
            <p className="mt-1.5 text-[14px] leading-relaxed text-encre-2">
              Glisse un bloc depuis la palette, puis relie l'Entrée à l'Agent et l'Agent à la Sortie. Les outils se
              branchent sous l'Agent.
            </p>
          </div>
        </div>
      )}

      {erreursGlobales.length > 0 && (
        <div className="absolute left-1/2 top-4 w-[min(520px,90%)] -translate-x-1/2 rounded-lg border border-erreur/30 bg-erreur-clair px-4 py-2.5 text-[13px] text-erreur">
          {erreursGlobales.map((e, i) => (
            <div key={i}>{e.message}</div>
          ))}
        </div>
      )}
    </div>
  );
}
