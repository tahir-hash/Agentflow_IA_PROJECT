# AgentFlow

Une mini-plateforme no-code pour créer des agents IA. On dessine l'agent sur un canevas (React Flow), puis on discute avec lui en voyant chaque appel d'outil en direct. Le back-end transforme le workflow JSON en agent LangGraph, et cet agent utilise deux outils mis en bac à sable : **Tool01 Excel** (openpyxl) et **Tool02 Fichiers**.

Pour comprendre le code fichier par fichier, voir [`EXPLICATIONS.md`](EXPLICATIONS.md).

## Lancer avec Docker Compose (recommandé)

Il suffit de **Docker Desktop** et d'une clé d'API Gemini gratuite (Google AI Studio). Python et Node ne sont pas nécessaires : tout est construit dans les conteneurs.

```powershell
copy backend\.env.example backend\.env   # puis renseigner GOOGLE_API_KEY dans backend\.env
docker compose up --build
```

Puis ouvrir **http://localhost:8080**. Le scénario de démonstration est chargé automatiquement. L'API reste joignable sur http://localhost:8000/docs.

| Service | Image | Rôle |
|---|---|---|
| `api` | `backend/Dockerfile` (Python 3.13) | FastAPI + LangGraph, port 8000. Un contrôle de santé sur `/sante` indique quand l'API est prête. |
| `front` | `frontend/Dockerfile` (Node pour construire, nginx pour servir) | L'interface, port 8080. Démarre une fois l'API prête ; nginx relaie `/api` vers `api` sans tamponner le flux SSE. |

Les volumes :

| Volume | Monté sur | Contenu |
|---|---|---|
| `./backend/workspace` (dossier de ton disque) | `/app/workspace` | **Le dossier de travail des outils.** Ce que l'agent lit, écrit ou déplace est visible directement dans `backend/workspace`, et survit au conteneur. |
| `donnees` (volume nommé) | `/app/var` | Les bases SQLite : workflows, exécutions, journal des outils, checkpoints. |

Commandes utiles :

```powershell
docker compose exec api python -m scripts.reinitialiser   # remettre le dossier de travail à zéro
docker compose logs -f api                                # suivre les journaux de l'API
docker compose down                                       # arrêter (les volumes sont conservés)
docker compose down -v                                    # arrêter et effacer la base (volume donnees)
```

Après une modification du code, relancer `docker compose up --build` pour reconstruire les images.

## Lancer en mode développement (sans Docker)

Pour modifier le code avec rechargement automatique. Prérequis : **Python 3.11 à 3.13** (Python 3.15 n'a pas encore toutes les dépendances précompilées) et **Node.js 20 ou plus récent**.

Installation, dans PowerShell :

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env      # puis renseigner GOOGLE_API_KEY dans .env

cd ..\frontend
npm install
```

Puis deux terminaux :

```powershell
# Terminal 1 — l'API (dossier backend, venv activé)
python -m uvicorn app.api:app --reload

# Terminal 2 — l'interface (dossier frontend)
npm run dev
```

Et ouvrir **http://localhost:5173** : Vite relaie `/api` vers FastAPI, comme nginx en production.

Autres commandes du back-end :

```powershell
python -m pytest                 # 66 tests, sans réseau (modèle simulé)
python -m scripts.reinitialiser  # remet workspace/ dans son état initial
python -m scripts.demo           # le même scénario, dans le terminal
```

## Utiliser l'interface

1. **Composer** : glisser les blocs de la palette sur le canevas. Relier l'Entrée à l'Agent, l'Agent à la Sortie, et brancher les outils sur la poignée « outils », sous l'Agent. Une connexion interdite est refusée.
2. **Configurer** : cliquer sur un bloc ouvre ses réglages dans l'onglet Bloc (modèle et prompt de l'agent, dossier et droits des outils).
3. **Valider** : les problèmes s'affichent sur le bloc concerné. **Enregistrer** (ou Ctrl+S) sauvegarde le workflow en JSON côté serveur.
4. **Exécuter** : dans l'onglet Discussion, envoyer une demande. Chaque bloc s'allume pendant qu'il travaille, et la trace montre chaque appel d'outil avec ses arguments et son résultat.
5. **Autoriser ou refuser** : avant chaque écriture, l'agent se met en pause et une carte montre ce qui va changer. Quand le modèle demande plusieurs écritures dans le même tour, **Tout autoriser (N)** les valide d'un coup ; les écritures des tours suivants demandent à nouveau ton accord.
6. **Fichiers produits** : à la fin, les fichiers écrits par l'agent sont listés avec deux icônes : l'aperçu (tableau Excel ou texte, sans quitter l'interface) et le téléchargement. La fenêtre d'aperçu propose aussi « Télécharger ».
7. **Historique** : le détail de chaque exécution, avec ses fichiers produits et le **journal des appels d'outils** (fonction, durée, statut, arguments, résultat). On peut aussi la relire dans la discussion.
8. **Gérer les workflows** : le menu à côté du nom ouvre un workflow enregistré, en crée un nouveau (canevas vide) ou en supprime un ; le bouton **Supprimer** retire le workflow ouvert et son historique. **Exporter / Importer** : enregistrer le workflow dans un fichier JSON, ou en charger un.

Le bloc Agent propose les modèles Gemini par leur nom commercial (Gemini 3.5 Flash-Lite, Gemini 3.1 Pro…) ; l'identifiant technique (`gemini-3.5-flash-lite`) est enregistré dans le JSON.

## Architecture

```
frontend/src/
  lib/store.ts        état du canevas et de l'exécution (Zustand)
  lib/api.ts          appels HTTP et abonnement au flux SSE
  blocs/              catalogue des blocs et bloc personnalisé React Flow
  components/         barre du haut, palette, canevas, réglages, discussion, historique

docker-compose.yml    deux services (api, front) et deux volumes (workspace, donnees)

backend/app/
  securite.py         chemins sûrs, liste blanche, verrous, écriture atomique, erreurs en texte
  outils/excel.py     Tool01 : fabrique_excel(config) -> outils LangChain
  outils/fichiers.py  Tool02 : fabrique_fs(config)
  workflow.py         contrat JSON (un modèle Pydantic par bloc) + valider()
  modeles.py          création du modèle (Gemini ; Groq et Ollama possibles côté serveur) + modèle simulé des tests
  compilateur.py      JSON -> StateGraph (modele, validation, outils) + checkpointer
  moteur.py           exécution en flux -> événements
  diffusion.py        canal d'événements par exécution, lu par le flux SSE
  production.py       fichiers produits par une exécution et leur aperçu
  stockage.py         SQLite : workflows, exécutions, journal des appels d'outils
  api.py              FastAPI
```

Le graphe : `START → modele → (appels d'outils ?) → validation → outils → modele … → END`. Le nœud `validation` déclenche un `interrupt()` avant chaque fonction d'écriture d'un bloc dont `human_review` est vrai. La reprise se fait avec `Command(resume=…)` sur le même `thread_id`. Une écriture refusée n'est pas exécutée, et le modèle reçoit un message de refus.

## API

| Méthode | Route | Rôle |
|---|---|---|
| GET | /workflows | Liste des workflows |
| DELETE | /workflows/{id} | Supprimer un workflow, ses exécutions et leur journal |
| POST | /workflows | Créer (renvoie aussi les erreurs de validation) |
| GET, PUT | /workflows/{id} | Charger, enregistrer |
| POST | /workflows/{id}/validate | Erreurs par bloc |
| POST | /workflows/{id}/runs | Démarrer une exécution, renvoie `run_id` (`?attendre=true` : répondre à la prochaine pause) |
| GET | /runs/{run_id}/events | Flux SSE : `node_start`, `tool_call`, `tool_result`, `interrupt`, `message`, `end`, `erreur` |
| POST | /runs/{run_id}/decision | Approuver ou refuser l'action en attente (`tout_le_tour` : approuver aussi les écritures restantes du même tour) |
| GET | /runs/{run_id}/appels | Journal des appels d'outils de l'exécution |
| GET | /runs/{run_id}/fichiers | Fichiers écrits ou déplacés par l'exécution |
| GET | /fichiers/apercu?chemin=… | Aperçu en lecture seule d'un fichier de `workspace/` (jamais en dehors) |
| GET | /fichiers/telecharger?chemin=… | Télécharger un fichier de `workspace/` (jamais en dehors) |
| GET | /runs/{run_id}, /workflows/{id}/runs | Détail, historique |
| GET | /dossiers | Dossiers proposés comme racine d'un outil |

L'exécution tourne en arrière-plan. Le flux SSE rejoue d'abord les événements déjà produits, puis transmet la suite en direct. Il reste ouvert pendant une pause : la décision fait repartir l'agent sur le même flux. Après une coupure, le navigateur renvoie `Last-Event-ID` et le flux reprend sans doublon.

## Sécurité des outils

- Tout chemin est résolu, puis on vérifie qu'il reste sous la racine du bloc : `..`, les chemins absolus (POSIX, Windows, UNC), `~`, l'octet nul et les liens symboliques sortants sont refusés.
- Les dossiers racines doivent être dans `workspace/`. Le modèle ne les choisit jamais : ils viennent de la configuration du bloc.
- Liste blanche d'extensions, 20 Ko maximum en lecture de texte, 500 lignes Excel maximum, pas d'écrasement sans `ecraser=true`.
- Toute erreur devient un message lisible par le modèle ; l'agent ne s'arrête jamais sur une exception.
- `data_only=True` en lecture : openpyxl lit les valeurs en cache, et le modèle en est prévenu.
- `ToolNode` exécute en parallèle les appels d'un même tour : un verrou par fichier et un enregistrement atomique empêchent toute corruption.
- Chaque appel d'outil est journalisé : workflow, exécution, fonction, arguments, durée, statut, résultat.

## Choix techniques

- **Listes d'objets** (`[{"cellule": "G2", "valeur": 14.5}]`) plutôt qu'un dictionnaire libre : avec Gemini, un `dict` sans propriétés déclarées arrive vide dans le schéma de l'outil.
- **`excel_calculer` et `excel_ecrire_calcul`**, ajoutés à Tool01 : quand le modèle calculait de tête, les 25 moyennes générales étaient fausses ; quand il recopiait les résultats, il a inventé un étudiant. Le modèle donne maintenant une formule modèle (`{n}` = numéro de ligne) ; Python calcule, trie, attribue les rangs et écrit. L'évaluateur analyse la formule avec `ast`, sans `eval`.
- `max_iterations` est compté dans l'état ; la limite de récursion de LangGraph vaut `3 × max_iterations + 5`.
- Mémoire : avec `memory` activée, les messages d'une même conversation partagent le `thread_id`.
- Une exécution garde une copie figée du workflow : une modification pendant une pause ne casse pas la reprise.
- Les types de blocs `input` et `output` portent les mêmes noms que les nœuds intégrés de React Flow : leur habillage par défaut est neutralisé en CSS.

## Limites connues

- La qualité dépend du modèle, qui doit choisir les bonnes formules. Les calculs sont tout ou rien, et la carte d'autorisation montre les formules avant l'écriture.
