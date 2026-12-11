import { Download, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api, urlTelechargement } from "../lib/api";
import { useAtelier } from "../lib/store";
import type { Apercu } from "../lib/types";

const formater = (v: unknown) =>
  v === null || v === undefined
    ? ""
    : typeof v === "number"
      ? v.toLocaleString("fr-FR", { maximumFractionDigits: 2 })
      : String(v);

/** Aperçu en lecture seule d'un fichier produit par l'agent. */
export function ApercuFichier() {
  const chemin = useAtelier((e) => e.apercu);
  const fermer = () => useAtelier.getState().ouvrirApercu(null);
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [feuille, setFeuille] = useState(0);

  useEffect(() => {
    if (!chemin) return;
    setApercu(null);
    setErreur(null);
    setFeuille(0);
    api
      .apercu(chemin)
      .then(setApercu)
      .catch((e) => setErreur(e.message));
  }, [chemin]);

  useEffect(() => {
    const echap = (e: KeyboardEvent) => e.key === "Escape" && fermer();
    window.addEventListener("keydown", echap);
    return () => window.removeEventListener("keydown", echap);
  }, []);

  if (!chemin) return null;
  const onglet = apercu?.type === "excel" ? apercu.feuilles[feuille] : null;
  const [entete, ...lignes] = onglet?.lignes ?? [];

  return (
    <div
      className="fixed inset-0 z-40 grid place-items-center bg-encre/30 p-6"
      onClick={fermer}
      role="dialog"
      aria-modal="true"
      aria-label={`Aperçu de ${chemin}`}
    >
      <div
        className="flex max-h-[85vh] w-[min(920px,100%)] flex-col overflow-hidden rounded-xl border border-filet bg-surface shadow-[0_24px_64px_-24px_rgb(24_32_43/0.45)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-filet px-5 py-3.5">
          <div className="min-w-0 flex-1">
            <div className="text-[15px] font-semibold">Aperçu</div>
            <div className="truncate font-mono text-[12px] text-encre-2">{chemin}</div>
          </div>
          <a
            href={urlTelechargement(chemin)}
            download={chemin.split("/").pop()}
            className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[13px] font-medium text-action hover:bg-action-clair"
            title="Télécharger le fichier"
          >
            <Download size={16} /> Télécharger
          </a>
          <button
            type="button"
            onClick={fermer}
            className="grid size-8 place-items-center rounded-md text-encre-2 hover:bg-papier"
            aria-label="Fermer l'aperçu"
          >
            <X size={17} />
          </button>
        </div>

        {apercu?.type === "excel" && apercu.feuilles.length > 1 && (
          <div className="flex gap-1 overflow-x-auto border-b border-filet px-4 pt-2" role="tablist">
            {apercu.feuilles.map((f, i) => (
              <button
                key={f.nom}
                type="button"
                role="tab"
                aria-selected={i === feuille}
                onClick={() => setFeuille(i)}
                className={`relative whitespace-nowrap px-3 pb-2 pt-1 text-[13px] ${
                  i === feuille ? "font-medium text-encre" : "text-encre-2 hover:text-encre"
                }`}
              >
                {f.nom}
                {i === feuille && <span className="absolute inset-x-2 bottom-0 h-[2px] rounded-full bg-excel" />}
              </button>
            ))}
          </div>
        )}

        <div className="defile min-h-0 flex-1 overflow-auto">
          {erreur && <div className="m-5 rounded-lg bg-erreur-clair px-3 py-2.5 text-[13px] text-erreur">{erreur}</div>}
          {!apercu && !erreur && <div className="px-5 py-8 text-[13px] text-encre-2">Chargement…</div>}
          {onglet && (
            <table className="w-full border-collapse text-[13px] tabular-nums">
              {entete && (
                <thead className="sticky top-0 bg-surface">
                  <tr>
                    {entete.map((c, j) => (
                      <th
                        key={j}
                        className="whitespace-nowrap border-b-[1.5px] border-encre px-3 py-2 text-left font-semibold"
                      >
                        {formater(c)}
                      </th>
                    ))}
                  </tr>
                </thead>
              )}
              <tbody>
                {lignes.map((ligne, i) => (
                  <tr key={i} className="hover:bg-papier/60">
                    {ligne.map((c, j) => (
                      <td
                        key={j}
                        className={`whitespace-nowrap border-b border-filet px-3 py-1.5 ${typeof c === "number" ? "text-right" : ""}`}
                      >
                        {formater(c)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {apercu?.type === "texte" && (
            <pre className="whitespace-pre-wrap px-5 py-4 font-mono text-[12.5px] leading-relaxed">{apercu.texte}</pre>
          )}
        </div>
        {(onglet?.tronque || (apercu?.type === "texte" && apercu.tronque)) && (
          <div className="border-t border-filet px-5 py-2 text-[12px] text-encre-2">
            Aperçu limité au début du fichier.
          </div>
        )}
      </div>
    </div>
  );
}
