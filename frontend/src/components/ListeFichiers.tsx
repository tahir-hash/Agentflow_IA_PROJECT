import { Download, Eye, FileSpreadsheet, FileText } from "lucide-react";
import { urlTelechargement } from "../lib/api";
import { useAtelier } from "../lib/store";

const BOUTON_ICONE =
  "grid size-8 place-items-center rounded-md text-encre-2 transition-colors hover:bg-action-clair hover:text-action";

/** Les fichiers produits par une exécution, chacun avec son aperçu et son téléchargement. */
export function ListeFichiers({ fichiers }: { fichiers: string[] }) {
  const ouvrirApercu = useAtelier((e) => e.ouvrirApercu);
  return (
    <ul className="mt-2 space-y-0.5">
      {fichiers.map((chemin) => {
        const excel = chemin.endsWith(".xlsx");
        const Icone = excel ? FileSpreadsheet : FileText;
        const nom = chemin.split("/").pop();
        return (
          <li key={chemin} className="flex items-center gap-2.5">
            <Icone
              size={15}
              className="shrink-0"
              style={{ color: excel ? "var(--color-excel)" : "var(--color-fichiers)" }}
            />
            <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-encre-2" title={chemin}>
              {chemin.replace(/^workspace\//, "")}
            </span>
            <button
              type="button"
              onClick={() => ouvrirApercu(chemin)}
              className={BOUTON_ICONE}
              title="Aperçu"
              aria-label={`Aperçu de ${nom}`}
            >
              <Eye size={16} />
            </button>
            <a
              href={urlTelechargement(chemin)}
              download={nom}
              className={BOUTON_ICONE}
              title="Télécharger"
              aria-label={`Télécharger ${nom}`}
            >
              <Download size={16} />
            </a>
          </li>
        );
      })}
    </ul>
  );
}
