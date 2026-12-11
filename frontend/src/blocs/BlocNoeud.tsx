import { useShallow } from "zustand/react/shallow";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Check, LoaderCircle, Pause, X } from "lucide-react";
import type { CSSProperties } from "react";
import { useAtelier } from "../lib/store";
import type { Bloc, TypeBloc } from "../lib/types";
import { CATALOGUE, nomModele } from "./catalogue";

const LIBELLES_STATUT = {
  actif: "En cours",
  attente: "Attend ta validation",
  fait: "Terminé",
  erreur: "Erreur",
} as const;

function resume(type: TypeBloc, d: Record<string, unknown>): string[] {
  switch (type) {
    case "input":
      return [(d.welcome_message as string) || "Message de l'utilisateur"];
    case "agent":
      return [
        d.model ? nomModele(d.model as string) : "Aucun modèle choisi",
        `${d.max_iterations} itérations max, ${d.memory ? "avec" : "sans"} mémoire`,
      ];
    case "excel_tool":
      return [
        d.root as string,
        d.allow_write ? (d.human_review ? "Écriture avec ta validation" : "Écriture sans validation") : "Lecture seule",
      ];
    case "fs_tool":
      return [
        d.root as string,
        `${((d.extensions as string[]) ?? []).join(" ")}${d.allow_delete ? ", suppression permise" : ""}`,
      ];
    case "output":
      return [d.format === "markdown" ? "Réponse mise en forme" : "Texte brut"];
  }
}

export function BlocNoeud({ id, type, data, selected }: NodeProps<Bloc>) {
  const def = CATALOGUE[type as TypeBloc];
  const statut = useAtelier((e) => e.statuts[id] ?? "repos");
  const erreurs = useAtelier(useShallow((e) => e.erreurs?.filter((x) => x.noeud_id === id) ?? []));
  const lignes = resume(type as TypeBloc, data);
  const enErreur = erreurs.length > 0 || statut === "erreur";

  const halo =
    statut === "attente"
      ? "var(--color-attente)"
      : enErreur
        ? "var(--color-erreur)"
        : statut === "actif"
          ? def.couleur
          : selected
            ? "var(--color-action)"
            : "transparent";

  const style = {
    "--halo": `color-mix(in srgb, ${halo} 28%, transparent)`,
    "--pigment": def.couleur,
    boxShadow: halo === "transparent" ? undefined : `0 0 0 3px color-mix(in srgb, ${halo} 28%, transparent)`,
    borderColor: halo === "transparent" ? undefined : halo,
  } as CSSProperties;

  return (
    <div
      style={style}
      className={`group relative w-[236px] rounded-[10px] border border-filet bg-surface transition-[border-color,box-shadow] duration-200 ${
        statut === "actif" ? "bloc-actif" : ""
      }`}
    >
      <div className="absolute inset-y-0 left-0 w-[5px] rounded-l-[10px]" style={{ background: def.couleur }} />
      <div className="py-3 pl-5 pr-3">
        <div className="flex items-center gap-2.5">
          <span
            className="grid size-7 shrink-0 place-items-center rounded-md"
            style={{ background: `color-mix(in srgb, ${def.couleur} 12%, white)`, color: def.couleur }}
          >
            <def.Icone size={16} strokeWidth={2} />
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-[620] leading-tight">{def.nom}</div>
            <div className="truncate text-[11.5px] text-encre-3">{id}</div>
          </div>
          <Pastille statut={statut} enErreur={enErreur} />
        </div>
        <div className="mt-2.5 space-y-0.5">
          {lignes.map((l, i) => (
            <div key={i} className={`truncate text-[12.5px] ${i === 0 ? "text-encre" : "text-encre-2"}`} title={l}>
              {l}
            </div>
          ))}
        </div>
        {statut !== "repos" && statut !== "fait" && (
          <div
            className="mt-2 text-[11.5px] font-medium"
            style={{
              color:
                statut === "attente"
                  ? "var(--color-attente)"
                  : statut === "erreur"
                    ? "var(--color-erreur)"
                    : def.couleur,
            }}
          >
            {LIBELLES_STATUT[statut]}
          </div>
        )}
        {erreurs.length > 0 && (
          <div className="mt-2 rounded-md bg-erreur-clair px-2 py-1.5 text-[11.5px] leading-snug text-erreur">
            {erreurs[0].message}
            {erreurs.length > 1 && ` (+${erreurs.length - 1})`}
          </div>
        )}
      </div>

      {type === "input" && <Handle type="source" position={Position.Right} />}
      {type === "agent" && (
        <>
          <Handle type="target" position={Position.Left} id="in" />
          <Handle type="source" position={Position.Right} />
          <Handle
            type="target"
            position={Position.Bottom}
            id="tools"
            style={{ background: "var(--color-surface)", borderColor: "var(--pigment)", width: 13, height: 13 }}
          />
          <span className="pointer-events-none absolute -bottom-[27px] left-1/2 -translate-x-1/2 text-[11px] text-encre-3">
            outils
          </span>
        </>
      )}
      {(type === "excel_tool" || type === "fs_tool") && (
        <Handle type="source" position={Position.Top} style={{ borderColor: def.couleur }} />
      )}
      {type === "output" && <Handle type="target" position={Position.Left} />}
    </div>
  );
}

function Pastille({ statut, enErreur }: { statut: string; enErreur: boolean }) {
  if (enErreur)
    return (
      <span className="grid size-5 place-items-center rounded-full bg-erreur text-white">
        <X size={12} strokeWidth={3} />
      </span>
    );
  if (statut === "actif")
    return <LoaderCircle size={17} className="animate-spin text-encre-2 motion-reduce:animate-none" />;
  if (statut === "attente")
    return (
      <span className="grid size-5 place-items-center rounded-full bg-attente text-white">
        <Pause size={11} strokeWidth={3} />
      </span>
    );
  if (statut === "fait")
    return (
      <span className="grid size-5 place-items-center rounded-full bg-ok text-white">
        <Check size={12} strokeWidth={3} />
      </span>
    );
  return null;
}
