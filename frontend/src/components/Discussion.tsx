import { ArrowUp, Ban, Check, ChevronRight, LoaderCircle, Pause, ShieldCheck, SquarePen, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { couleurFonction, nomFonction } from "../blocs/catalogue";
import { useAtelier } from "../lib/store";
import { ListeFichiers } from "./ListeFichiers";
import type { ElementFil } from "../lib/types";

const DEMANDE_SCENARIO =
  "Calcule la moyenne de chaque étudiant, ajoute une colonne Moyenne, crée resultats.xlsx avec le classement, puis range les anciens fichiers dans un dossier archives";

export function Discussion() {
  const fil = useAtelier((e) => e.fil);
  const statutRun = useAtelier((e) => e.statutRun);
  const relecture = useAtelier((e) => e.relecture);
  const format = useAtelier((e) => (e.blocs.find((b) => b.type === "output")?.data.format as string) ?? "markdown");
  const { envoyer, nouvelleConversation } = useAtelier.getState();
  const bas = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bas.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [fil.length, statutRun]);

  const occupe = statutRun === "en_cours" || statutRun === "en_attente";
  const vide = !fil.some((x) => x.genre === "utilisateur");

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 border-b border-filet px-5 py-3">
        <div className="flex-1">
          <div className="text-[15px] font-semibold leading-tight">Discussion</div>
          <EtatExecution />
        </div>
        <button
          type="button"
          onClick={nouvelleConversation}
          disabled={occupe}
          className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[13px] text-encre-2 hover:bg-papier hover:text-encre disabled:opacity-40"
        >
          <SquarePen size={15} /> Nouvelle conversation
        </button>
      </div>

      {relecture && (
        <div className="flex items-center gap-2 border-b border-filet bg-action-clair px-5 py-2 text-[12.5px] text-action">
          <span className="flex-1">Relecture de l'exécution du {relecture.date}</span>
          <button
            type="button"
            onClick={nouvelleConversation}
            className="font-medium underline-offset-2 hover:underline"
          >
            Fermer
          </button>
        </div>
      )}

      <div className="defile flex-1 overflow-y-auto px-5 py-4">
        <div className="space-y-3">
          {fil.map((el) => (
            <Element key={el.cle} el={el} format={format} />
          ))}
          <FichiersProduits />
          {statutRun === "en_cours" && (
            <div className="flex items-center gap-2 pl-1 text-[13px] text-encre-2">
              <LoaderCircle size={15} className="animate-spin motion-reduce:animate-none" /> L'agent travaille…
            </div>
          )}
        </div>
        {vide && !relecture && (
          <div className="mt-6 rounded-lg border border-dashed border-filet px-4 py-4">
            <div className="text-[13.5px] font-medium">Essayer le scénario de démonstration</div>
            <p className="mt-1 text-[12.5px] leading-relaxed text-encre-2">{DEMANDE_SCENARIO}.</p>
            <button
              type="button"
              onClick={() => envoyer(DEMANDE_SCENARIO)}
              disabled={occupe}
              className="mt-3 rounded-md bg-action px-3 py-1.5 text-[13px] font-medium text-white hover:bg-action/90 disabled:opacity-50"
            >
              Envoyer cette demande
            </button>
          </div>
        )}
        <div ref={bas} />
      </div>

      <Composeur occupe={occupe} />
    </div>
  );
}

function EtatExecution() {
  const statut = useAtelier((e) => e.statutRun);
  const textes = {
    en_cours: ["L'agent travaille", "var(--color-agent)"],
    en_attente: ["Validation attendue", "var(--color-attente)"],
    termine: ["Terminé", "var(--color-ok)"],
    erreur: ["Interrompu par une erreur", "var(--color-erreur)"],
  } as const;
  if (!statut) return <div className="text-[12.5px] text-encre-2">Prêt</div>;
  const [texte, couleur] = textes[statut];
  return (
    <div className="flex items-center gap-1.5 text-[12.5px]" style={{ color: couleur }}>
      <span className="size-1.5 rounded-full" style={{ background: couleur }} />
      {texte}
    </div>
  );
}

function Composeur({ occupe }: { occupe: boolean }) {
  const [texte, setTexte] = useState("");
  const envoyer = useAtelier((e) => e.envoyer);
  const soumettre = () => {
    const t = texte.trim();
    if (!t || occupe) return;
    setTexte("");
    void envoyer(t);
  };
  return (
    <div className="border-t border-filet px-4 py-3">
      <div className="flex items-end gap-2 rounded-lg border border-filet bg-white px-3 py-2 focus-within:border-action focus-within:ring-2 focus-within:ring-action/15">
        <textarea
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              soumettre();
            }
          }}
          rows={Math.min(5, Math.max(1, texte.split("\n").length))}
          placeholder={occupe ? "L'agent travaille, attends la fin…" : "Écris ta demande à l'agent"}
          className="max-h-32 flex-1 resize-none bg-transparent py-1 text-[14px] leading-snug outline-none placeholder:text-encre-3"
          aria-label="Message pour l'agent"
        />
        <button
          type="button"
          onClick={soumettre}
          disabled={occupe || !texte.trim()}
          className="grid size-8 shrink-0 place-items-center rounded-md bg-action text-white transition-opacity disabled:opacity-35"
          aria-label="Envoyer"
        >
          <ArrowUp size={17} />
        </button>
      </div>
      <div className="mt-1.5 px-1 text-[11.5px] text-encre-3">
        Entrée pour envoyer, Maj + Entrée pour aller à la ligne.
      </div>
    </div>
  );
}

function Element({ el, format }: { el: ElementFil; format: string }) {
  switch (el.genre) {
    case "accueil":
      return <div className="rounded-lg bg-papier px-3.5 py-2.5 text-[13.5px] text-encre-2">{el.texte}</div>;
    case "utilisateur":
      return (
        <div className="flex justify-end">
          <div className="max-w-[88%] whitespace-pre-wrap rounded-lg rounded-br-sm bg-action px-3.5 py-2.5 text-[14px] leading-snug text-white">
            {el.texte}
          </div>
        </div>
      );
    case "agent":
      return el.final ? (
        <div
          className="rounded-lg border border-filet bg-white px-4 py-3"
          style={{ borderLeft: "4px solid var(--color-sortie)" }}
        >
          <div className="mb-1.5 text-[12px] font-medium" style={{ color: "var(--color-sortie)" }}>
            Réponse finale
          </div>
          {format === "markdown" ? (
            <div className="prose-agent">
              <Markdown remarkPlugins={[remarkGfm]}>{el.texte}</Markdown>
            </div>
          ) : (
            <div className="whitespace-pre-wrap text-[14px] leading-relaxed">{el.texte}</div>
          )}
        </div>
      ) : (
        <div className="prose-agent pl-1 text-encre-2">
          <Markdown remarkPlugins={[remarkGfm]}>{el.texte}</Markdown>
        </div>
      );
    case "outil":
      return <AppelOutil el={el} />;
    case "validation":
      return <CarteValidation el={el} />;
    case "auto":
      return (
        <div className="flex items-center gap-2 px-1 text-[12.5px] text-ok">
          <ShieldCheck size={14} />
          <span>Autorisé avec le reste du tour : {nomFonction(el.outil).toLowerCase()}</span>
        </div>
      );
    case "erreur":
      return (
        <div className="rounded-lg bg-erreur-clair px-3.5 py-2.5 text-[13px] leading-snug text-erreur">{el.texte}</div>
      );
  }
}

function AppelOutil({ el }: { el: Extract<ElementFil, { genre: "outil" }> }) {
  const [ouvert, setOuvert] = useState(false);
  const couleur = couleurFonction(el.outil);
  const icone = {
    en_cours: <LoaderCircle size={14} className="animate-spin text-encre-2 motion-reduce:animate-none" />,
    ok: <Check size={14} strokeWidth={2.6} className="text-ok" />,
    erreur: <X size={14} strokeWidth={2.6} className="text-erreur" />,
    refuse: <Ban size={14} className="text-attente" />,
    attente: (
      <span className="flex items-center gap-1 text-[11.5px] text-attente">
        <Pause size={13} strokeWidth={2.6} /> en attente
      </span>
    ),
  }[el.etat];
  return (
    <div className="rounded-md border border-filet bg-white">
      <button
        type="button"
        onClick={() => setOuvert(!ouvert)}
        aria-expanded={ouvert}
        className="flex w-full items-center gap-2.5 px-3 py-2 text-left"
      >
        <span className="h-4 w-[3px] rounded-full" style={{ background: couleur }} />
        <span className="flex-1 truncate text-[13px]">
          <span className="font-medium">{nomFonction(el.outil)}</span>
          <span className="text-encre-3"> {resumeArguments(el.arguments)}</span>
        </span>
        {icone}
        <ChevronRight size={14} className={`text-encre-3 transition-transform ${ouvert ? "rotate-90" : ""}`} />
      </button>
      {ouvert && (
        <div className="space-y-2 border-t border-filet px-3 py-2.5">
          <Bloc titre="Arguments" texte={JSON.stringify(el.arguments, null, 2)} />
          {el.resultat !== undefined && <Bloc titre="Résultat" texte={joli(el.resultat)} />}
        </div>
      )}
    </div>
  );
}

function Bloc({ titre, texte }: { titre: string; texte: string }) {
  return (
    <div>
      <div className="mb-1 text-[11.5px] font-medium text-encre-2">{titre}</div>
      <pre className="defile max-h-56 overflow-auto rounded bg-papier px-2.5 py-2 font-mono text-[11.5px] leading-relaxed text-encre">
        {texte}
      </pre>
    </div>
  );
}

const joli = (texte: string) => {
  try {
    return JSON.stringify(JSON.parse(texte), null, 2);
  } catch {
    return texte;
  }
};

function resumeArguments(a: Record<string, unknown>): string {
  const morceaux = [a.fichier ?? a.fichier_source, a.feuille, a.plage, a.dossier, a.source].filter(
    (x): x is string => typeof x === "string",
  );
  return morceaux.join(", ");
}

/** La carte « bon pour accord » : ce qui va changer, puis ta décision. */
function CarteValidation({ el }: { el: Extract<ElementFil, { genre: "validation" }> }) {
  const decider = useAtelier((e) => e.decider);
  const [motif, setMotif] = useState("");
  const [refus, setRefus] = useState(false);
  const decide = el.decision;

  if (decide)
    return (
      <div
        className="flex items-center gap-2 rounded-md px-1 text-[12.5px]"
        style={{ color: decide.approuve ? "var(--color-ok)" : "var(--color-erreur)" }}
      >
        {decide.approuve ? <ShieldCheck size={14} /> : <Ban size={14} />}
        <span>
          {decide.approuve
            ? decide.toutLeTour
              ? "Tu as tout autorisé à partir de"
              : "Tu as autorisé"
            : "Tu as refusé"}{" "}
          : {nomFonction(el.outil).toLowerCase()}
          {!decide.approuve && decide.motif ? ` (${decide.motif})` : ""}
        </span>
      </div>
    );

  return (
    <div
      className="overflow-hidden rounded-lg border bg-white"
      style={{
        borderColor: "var(--color-attente)",
        boxShadow: "0 0 0 3px color-mix(in srgb, var(--color-attente) 18%, transparent)",
      }}
    >
      <div className="flex items-center gap-2.5 px-4 pt-3" style={{ color: "var(--color-attente)" }}>
        <ShieldCheck size={17} />
        <span className="text-[13px] font-semibold">Autoriser cette écriture ?</span>
      </div>
      <div className="px-4 pb-3 pt-1.5">
        <div className="text-[14px] font-medium">{nomFonction(el.outil)}</div>
        <Apercu outil={el.outil} a={el.arguments} />
      </div>
      <div className="border-t border-filet bg-attente-clair/60 px-4 py-3">
        {refus ? (
          <div className="space-y-2">
            <input
              autoFocus
              value={motif}
              onChange={(e) => setMotif(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && decider(false, motif)}
              placeholder="Motif du refus (facultatif)"
              className="w-full rounded-md border border-filet bg-white px-2.5 py-1.5 text-[13px] outline-none focus:border-action"
            />
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => decider(false, motif)}
                className="rounded-md bg-erreur px-3 py-1.5 text-[13px] font-medium text-white hover:bg-erreur/90"
              >
                Confirmer le refus
              </button>
              <button
                type="button"
                onClick={() => setRefus(false)}
                className="rounded-md px-3 py-1.5 text-[13px] text-encre-2 hover:bg-white"
              >
                Annuler
              </button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => decider(true, "")}
              className="rounded-md bg-ok px-3.5 py-1.5 text-[13px] font-medium text-white hover:bg-ok/90"
            >
              Autoriser
            </button>
            {el.restants.length > 1 && (
              <button
                type="button"
                onClick={() => decider(true, "", true)}
                className="rounded-md border border-ok/40 bg-white px-3.5 py-1.5 text-[13px] font-medium text-ok hover:border-ok"
                title="Autorise cette écriture et les suivantes demandées dans le même tour"
              >
                Tout autoriser ({el.restants.length})
              </button>
            )}
            <button
              type="button"
              onClick={() => setRefus(true)}
              className="rounded-md border border-filet bg-white px-3.5 py-1.5 text-[13px] font-medium text-encre hover:border-encre-3"
            >
              Refuser
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function Ligne({ cle, valeur }: { cle: string; valeur: string }) {
  return (
    <div className="flex gap-3 text-[12.5px] leading-relaxed">
      <span className="w-24 shrink-0 text-encre-2">{cle}</span>
      <span className="min-w-0 break-words">{valeur}</span>
    </div>
  );
}

function Apercu({ outil, a }: { outil: string; a: Record<string, unknown> }) {
  const s = (x: unknown) => (x === undefined || x === null ? "" : String(x));
  switch (outil) {
    case "excel_ecrire_calcul": {
      const entetes = (a.en_tetes as string[]) ?? [];
      const expressions = (a.expressions as string[]) ?? [];
      const decalage = a.rang ? 1 : 0;
      const tri = typeof a.trier_par === "number" ? entetes[a.trier_par + decalage] : null;
      return (
        <div className="mt-2 space-y-1">
          <Ligne
            cle="Fichier"
            valeur={`${s(a.fichier)}, feuille ${s(a.feuille)}, à partir de ${s(a.cellule_depart)}`}
          />
          <Ligne cle="Lignes lues" valeur={`${s(a.lignes)} de ${s(a.fichier_source)}`} />
          {tri && (
            <Ligne cle="Tri" valeur={`par ${tri}, du plus grand au plus petit${a.rang ? ", avec le rang" : ""}`} />
          )}
          <div className="mt-2 overflow-hidden rounded-md border border-filet">
            {entetes.slice(decalage).map((t, i) => (
              <div key={i} className="grid grid-cols-[110px_1fr] border-b border-filet last:border-b-0">
                <div className="bg-papier px-2 py-1.5 text-[12px] font-medium">{t}</div>
                <code className="break-all px-2 py-1.5 font-mono text-[11px] leading-relaxed text-encre-2">
                  {expressions[i]}
                </code>
              </div>
            ))}
          </div>
          <p className="pt-1 text-[12px] text-encre-2">
            Python calcule chaque ligne avec ces formules, puis écrit le tableau.
          </p>
        </div>
      );
    }
    case "excel_ecrire_cellules": {
      const cellules = (a.cellules as { cellule: string; valeur: unknown }[]) ?? [];
      return (
        <div className="mt-2 space-y-1">
          <Ligne cle="Fichier" valeur={`${s(a.fichier)}, feuille ${s(a.feuille)}`} />
          <Ligne
            cle="Cellules"
            valeur={`${cellules.length} : ${cellules
              .slice(0, 6)
              .map((c) => `${c.cellule} = ${s(c.valeur)}`)
              .join(", ")}${cellules.length > 6 ? "…" : ""}`}
          />
        </div>
      );
    }
    case "excel_creer_classeur":
      return (
        <div className="mt-2 space-y-1">
          <Ligne cle="Nouveau fichier" valeur={s(a.fichier)} />
          <Ligne
            cle="Feuilles"
            valeur={((a.feuilles as { nom: string; en_tetes?: string[] }[]) ?? [])
              .map((f) => (f.en_tetes?.length ? `${f.nom} (${f.en_tetes.join(", ")})` : f.nom))
              .join(" ; ")}
          />
          {Boolean(a.ecraser) && <Ligne cle="Attention" valeur="remplace le fichier s'il existe" />}
        </div>
      );
    case "excel_ajouter_feuille":
      return (
        <div className="mt-2 space-y-1">
          <Ligne cle="Fichier" valeur={s(a.fichier)} />
          <Ligne cle="Feuille" valeur={`${s(a.nom)} (${((a.en_tetes as string[]) ?? []).join(", ")})`} />
        </div>
      );
    case "fs_creer_dossier":
      return (
        <div className="mt-2">
          <Ligne cle="Dossier" valeur={s(a.dossier)} />
        </div>
      );
    case "fs_deplacer":
      return (
        <div className="mt-2 space-y-1">
          <Ligne cle="Fichier" valeur={s(a.source)} />
          <Ligne cle="Vers" valeur={s(a.destination)} />
        </div>
      );
    case "fs_ecrire_texte":
      return (
        <div className="mt-2 space-y-1">
          <Ligne cle="Fichier" valeur={s(a.fichier)} />
          <pre className="max-h-32 overflow-auto rounded bg-papier px-2 py-1.5 font-mono text-[11.5px]">
            {s(a.contenu)}
          </pre>
        </div>
      );
    case "fs_supprimer":
      return (
        <div className="mt-2">
          <Ligne cle="Fichier supprimé" valeur={s(a.fichier)} />
        </div>
      );
    default:
      return (
        <pre className="mt-2 overflow-auto rounded bg-papier px-2 py-1.5 font-mono text-[11.5px]">
          {JSON.stringify(a, null, 2)}
        </pre>
      );
  }
}

function FichiersProduits() {
  const fichiers = useAtelier((e) => e.fichiersProduits);
  if (!fichiers.length) return null;
  return (
    <div className="rounded-lg border border-filet bg-white px-4 py-3">
      <div className="text-[13px] font-semibold">Fichiers produits</div>
      <ListeFichiers fichiers={fichiers} />
    </div>
  );
}
