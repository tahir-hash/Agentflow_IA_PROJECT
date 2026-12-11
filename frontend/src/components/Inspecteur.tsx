import { useShallow } from "zustand/react/shallow";
import { Trash, X } from "lucide-react";
import { useEffect, useId, useState, type ReactNode } from "react";
import { CATALOGUE, MODELES_GEMINI } from "../blocs/catalogue";
import { api } from "../lib/api";
import { useAtelier } from "../lib/store";
import type { TypeBloc } from "../lib/types";

export function Inspecteur() {
  const selection = useAtelier((e) => e.selection);
  const bloc = useAtelier((e) => e.blocs.find((b) => b.id === e.selection));
  const erreurs = useAtelier(useShallow((e) => e.erreurs?.filter((x) => x.noeud_id === e.selection) ?? []));
  const { modifierDonnees, supprimerBloc } = useAtelier.getState();
  const [dossiers, setDossiers] = useState<string[]>([]);

  useEffect(() => {
    api
      .dossiers()
      .then(setDossiers)
      .catch(() => setDossiers([]));
  }, [selection]);

  if (!bloc) return <AucuneSelection />;

  const def = CATALOGUE[bloc.type as TypeBloc];
  const d = bloc.data;
  const maj = (patch: Record<string, unknown>) => modifierDonnees(bloc.id, patch);

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 border-b border-filet px-5 py-4">
        <span
          className="grid size-9 place-items-center rounded-lg"
          style={{ background: `color-mix(in srgb, ${def.couleur} 12%, white)`, color: def.couleur }}
        >
          <def.Icone size={18} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-[15px] font-semibold leading-tight">{def.nom}</div>
          <div className="text-[12.5px] text-encre-2">{def.role}</div>
        </div>
        <button
          type="button"
          onClick={() => supprimerBloc(bloc.id)}
          className="grid size-8 place-items-center rounded-md text-encre-2 hover:bg-erreur-clair hover:text-erreur"
          title="Supprimer ce bloc"
          aria-label="Supprimer ce bloc"
        >
          <Trash size={16} />
        </button>
      </div>

      <div className="defile flex-1 space-y-5 overflow-y-auto px-5 py-5">
        {erreurs.length > 0 && (
          <div className="rounded-lg bg-erreur-clair px-3 py-2.5 text-[13px] leading-snug text-erreur">
            {erreurs.map((e, i) => (
              <div key={i}>{e.message}</div>
            ))}
          </div>
        )}

        {bloc.type === "input" && (
          <Champ libelle="Message d'accueil" aide="Affiché en haut de la discussion.">
            {(id) => (
              <textarea
                id={id}
                rows={3}
                className={CHAMP}
                value={(d.welcome_message as string) ?? ""}
                onChange={(e) => maj({ welcome_message: e.target.value })}
                placeholder="Bonjour, que puis-je faire pour toi ?"
              />
            )}
          </Champ>
        )}

        {bloc.type === "agent" && (
          <>
            <Champ libelle="Fournisseur">
              {(id) => (
                <select
                  id={id}
                  className={CHAMP}
                  value="google_genai"
                  onChange={() => maj({ provider: "google_genai" })}
                >
                  <option value="google_genai">Google Gemini</option>
                </select>
              )}
            </Champ>
            <Champ libelle="Modèle" aide={`Identifiant : ${(d.model as string) || "aucun"}`}>
              {(id) => {
                const modele = (d.model as string) ?? "";
                const connu = MODELES_GEMINI.some((m) => m.id === modele);
                return (
                  <select
                    id={id}
                    className={CHAMP}
                    value={modele}
                    onChange={(e) => maj({ provider: "google_genai", model: e.target.value })}
                  >
                    {!connu && <option value={modele}>{modele || "Choisir un modèle"}</option>}
                    {MODELES_GEMINI.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.nom}
                      </option>
                    ))}
                  </select>
                );
              }}
            </Champ>
            <Consignes
              key={bloc.id}
              valeur={(d.system_prompt as string) ?? ""}
              changer={(system_prompt) => maj({ system_prompt })}
            />
            <Champ
              libelle={`Température : ${Number(d.temperature ?? 0).toFixed(1)}`}
              aide="0 = réponses stables, 2 = plus créatives."
            >
              {(id) => (
                <input
                  id={id}
                  type="range"
                  min={0}
                  max={2}
                  step={0.1}
                  value={Number(d.temperature ?? 0)}
                  onChange={(e) => maj({ temperature: Number(e.target.value) })}
                  className="w-full accent-[var(--color-action)]"
                />
              )}
            </Champ>
            <Champ libelle="Itérations maximum" aide="Au-delà, l'agent s'arrête : protège contre les boucles.">
              {(id) => (
                <input
                  id={id}
                  type="number"
                  min={1}
                  max={50}
                  className={`${CHAMP} w-28`}
                  value={Number(d.max_iterations ?? 10)}
                  onChange={(e) => maj({ max_iterations: Math.min(50, Math.max(1, Number(e.target.value) || 1)) })}
                />
              )}
            </Champ>
            <Interrupteur
              libelle="Mémoire"
              aide="L'agent se souvient des messages précédents de la conversation."
              actif={Boolean(d.memory)}
              changer={(v) => maj({ memory: v })}
            />
          </>
        )}

        {(bloc.type === "excel_tool" || bloc.type === "fs_tool") && (
          <>
            <Champ libelle="Dossier racine" aide="L'outil ne peut ni lire ni écrire en dehors.">
              {(id) => (
                <>
                  <input
                    id={id}
                    list={`${id}-dossiers`}
                    className={`${CHAMP} font-mono text-[12.5px]`}
                    value={(d.root as string) ?? ""}
                    onChange={(e) => maj({ root: e.target.value })}
                  />
                  <datalist id={`${id}-dossiers`}>
                    {dossiers.map((x) => (
                      <option key={x} value={x} />
                    ))}
                  </datalist>
                </>
              )}
            </Champ>
            {bloc.type === "fs_tool" && (
              <Champ libelle="Extensions autorisées" aide="Séparées par des espaces, ex. .xlsx .csv .txt">
                {(id) => (
                  <ListeExtensions
                    id={id}
                    valeur={(d.extensions as string[]) ?? []}
                    changer={(extensions) => maj({ extensions })}
                  />
                )}
              </Champ>
            )}
            <Interrupteur
              libelle="Écriture"
              aide={
                bloc.type === "excel_tool"
                  ? "Modifier et créer des classeurs."
                  : "Écrire, créer des dossiers, déplacer."
              }
              actif={Boolean(d.allow_write)}
              changer={(v) => maj({ allow_write: v })}
            />
            {bloc.type === "fs_tool" && (
              <Interrupteur
                libelle="Suppression"
                aide="Désactivée par défaut. Une suppression est définitive."
                actif={Boolean(d.allow_delete)}
                changer={(v) => maj({ allow_delete: v })}
              />
            )}
            <Interrupteur
              libelle="Validation humaine"
              aide="L'agent se met en pause avant chaque écriture et attend ton accord."
              actif={Boolean(d.human_review)}
              changer={(v) => maj({ human_review: v })}
            />
          </>
        )}

        {bloc.type === "output" && (
          <Champ libelle="Format de la réponse">
            {(id) => (
              <select
                id={id}
                className={CHAMP}
                value={(d.format as string) ?? "markdown"}
                onChange={(e) => maj({ format: e.target.value })}
              >
                <option value="markdown">Mise en forme (Markdown)</option>
                <option value="text">Texte brut</option>
              </select>
            )}
          </Champ>
        )}
      </div>
      <div className="border-t border-filet px-5 py-3 text-[12px] text-encre-3">
        Identifiant du bloc : <span className="font-mono text-encre-2">{bloc.id}</span>
      </div>
    </div>
  );
}

const CHAMP =
  "w-full rounded-md border border-filet bg-white px-2.5 py-1.5 text-[13.5px] text-encre outline-none transition-colors placeholder:text-encre-3 focus:border-action focus:ring-2 focus:ring-action/15";

function Champ({ libelle, aide, children }: { libelle: string; aide?: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-[13px] font-medium">
        {libelle}
      </label>
      {children(id)}
      {aide && <p className="mt-1 text-[12px] leading-snug text-encre-2">{aide}</p>}
    </div>
  );
}

/** Le prompt système reste réglable, mais n'est affiché que sur demande. */
function Consignes({ valeur, changer }: { valeur: string; changer: (v: string) => void }) {
  const [ouvert, setOuvert] = useState(false);
  const id = useId();
  const taille = valeur.trim().length;
  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="text-[13px] font-medium">Consignes de l'agent</div>
          <div className="text-[12px] text-encre-2">
            {taille ? `Définies (${taille.toLocaleString("fr-FR")} caractères)` : "Aucune consigne définie"}
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOuvert(!ouvert)}
          aria-expanded={ouvert}
          aria-controls={id}
          className="shrink-0 rounded-md border border-filet bg-white px-2.5 py-1 text-[12.5px] font-medium hover:border-encre-3"
        >
          {ouvert ? "Masquer" : "Modifier les consignes"}
        </button>
      </div>
      {ouvert && (
        <>
          <textarea
            id={id}
            rows={12}
            aria-label="Consignes de l'agent (prompt système)"
            className={`${CHAMP} mt-2 text-[13px] leading-relaxed`}
            value={valeur}
            onChange={(e) => changer(e.target.value)}
          />
          <p className="mt-1 text-[12px] leading-snug text-encre-2">
            Le prompt système : les règles permanentes envoyées au modèle avant chaque réponse.
          </p>
        </>
      )}
    </div>
  );
}

function Interrupteur({
  libelle,
  aide,
  actif,
  changer,
}: {
  libelle: string;
  aide: string;
  actif: boolean;
  changer: (v: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={actif}
      onClick={() => changer(!actif)}
      className="flex w-full items-start gap-3 text-left"
    >
      <span
        className={`relative mt-0.5 h-[20px] w-[34px] shrink-0 rounded-full transition-colors ${actif ? "bg-action" : "bg-filet"}`}
      >
        <span
          className={`absolute top-[2px] size-4 rounded-full bg-white shadow-sm transition-[left] ${actif ? "left-[16px]" : "left-[2px]"}`}
        />
      </span>
      <span>
        <span className="block text-[13.5px] font-medium leading-tight">{libelle}</span>
        <span className="mt-0.5 block text-[12px] leading-snug text-encre-2">{aide}</span>
      </span>
    </button>
  );
}

function ListeExtensions({ id, valeur, changer }: { id: string; valeur: string[]; changer: (v: string[]) => void }) {
  const [saisie, setSaisie] = useState("");
  const ajouter = () => {
    const nouvelles = saisie
      .split(/[\s,]+/)
      .map((x) => x.trim().toLowerCase())
      .filter(Boolean)
      .map((x) => (x.startsWith(".") ? x : `.${x}`));
    if (nouvelles.length) changer([...new Set([...valeur, ...nouvelles])]);
    setSaisie("");
  };
  return (
    <div className="flex flex-wrap items-center gap-1.5 rounded-md border border-filet bg-white px-2 py-1.5 focus-within:border-action">
      {valeur.map((x) => (
        <span key={x} className="flex items-center gap-1 rounded-full bg-papier py-0.5 pl-2 pr-1 font-mono text-[12px]">
          {x}
          <button
            type="button"
            onClick={() => changer(valeur.filter((y) => y !== x))}
            className="grid size-4 place-items-center rounded-full text-encre-2 hover:bg-filet"
            aria-label={`Retirer ${x}`}
          >
            <X size={11} />
          </button>
        </span>
      ))}
      <input
        id={id}
        value={saisie}
        onChange={(e) => setSaisie(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " " || e.key === ",") {
            e.preventDefault();
            ajouter();
          }
        }}
        onBlur={ajouter}
        className="min-w-[70px] flex-1 bg-transparent py-0.5 text-[13px] outline-none"
        placeholder={valeur.length ? "" : ".xlsx"}
      />
    </div>
  );
}

function AucuneSelection() {
  return (
    <div className="flex h-full flex-col justify-center px-8 text-center">
      <div className="text-[15px] font-semibold">Aucun bloc sélectionné</div>
      <p className="mt-1.5 text-[13.5px] leading-relaxed text-encre-2">
        Clique sur un bloc du canevas pour régler ses paramètres : modèle et consignes de l'agent, dossier et droits des
        outils.
      </p>
    </div>
  );
}
