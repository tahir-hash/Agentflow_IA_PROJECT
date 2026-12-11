# AgentFlow — Le projet expliqué simplement

Ce document explique à quoi sert chaque fichier du projet et comment les morceaux travaillent ensemble. Les mots techniques sont expliqués au passage, et un petit lexique se trouve à la fin. Pour installer et lancer le projet, voir `README.md`.

---

## 1. L'idée générale

AgentFlow permet de **décrire un assistant IA dans un fichier JSON** (une sorte de fiche de configuration), puis de le **faire fonctionner**.

Dans notre démonstration, l'assistant est celui de la scolarité. On lui demande de calculer les moyennes des étudiants, de créer un classement, puis de ranger les anciens fichiers. Il travaille sur le fichier `notes_M2GL.xlsx`.

On peut comparer le projet à une petite entreprise :

| Rôle | Qui le joue | Ce qu'il fait |
|---|---|---|
| **Le chef de projet** | Gemini, le modèle d'IA | Comprend la demande, décide quoi faire et dans quel ordre, puis écrit le compte rendu. Il ne touche jamais lui-même aux fichiers. |
| **Les ouvriers** | Les deux outils, Tool01 (Excel) et Tool02 (Fichiers) | Font le vrai travail : lire, calculer, écrire, déplacer. |
| **Le règlement intérieur** | Le bac à sable (`securite.py`) | Interdit aux ouvriers de sortir de leur dossier de travail. |
| **Le responsable qui signe** | Toi, l'utilisateur | Accepte ou refuse chaque modification avant qu'elle soit faite. |

Le parcours d'une demande :

```
Ta demande
   │
   ▼
Le fichier JSON est vérifié ............ workflow.py
   │
   ▼
L'assistant est assemblé ............... compilateur.py
   │
   ▼
Gemini réfléchit ──► pause : tu valides ──► les outils travaillent ──► retour à Gemini
   │                                                           (jusqu'à la fin)
   ▼
Chaque étape est affichée .............. moteur.py → demo.py ou l'API
```

---

## 2. Les fichiers, un par un

### `app/securite.py` — le règlement de sécurité

**En bref :** ce fichier contient les règles que **les deux outils doivent respecter**. Comme elles sont écrites à un seul endroit, une correction s'applique partout.

**Ce qu'il contient :**
- **`chemin_sur`** vérifie chaque chemin de fichier demandé par l'IA. Les chemins qui pourraient sortir du dossier autorisé sont refusés : `..` (« remonter d'un dossier »), `C:\...`, `/etc/...`, `~`, ou un raccourci (lien symbolique) qui pointe ailleurs. C'est la règle la plus importante du projet.
- **`verifier_extension`** n'accepte que certains types de fichiers (`.xlsx`, `.txt`, `.csv`…). C'est une **liste blanche** : ce qui n'est pas dans la liste est interdit.
- **`erreurs_en_texte`** transforme toute erreur en **phrase lisible** (« Feuille inconnue : Maths2 ») au lieu de faire planter le programme. L'IA lit la phrase et corrige sa demande.
- **`verrou_fichiers`** empêche deux opérations de toucher **le même fichier en même temps**. Comme dans une salle de bain : une seule personne à la fois. C'était nécessaire, car les outils travaillent parfois en parallèle et avaient abîmé le fichier Excel.
- **`remplacer_atomiquement`** écrit d'abord dans un **fichier temporaire**, puis le met à la place de l'original en une seule fois. Un fichier n'est donc jamais « à moitié écrit », même en cas de panne.
- **`marquer`** colle une étiquette sur chaque outil : « cet outil modifie des fichiers » et « il faut demander l'accord ». Le compilateur lit ces étiquettes pour savoir quand faire une pause.

**À retenir :** l'IA ne peut jamais sortir de son dossier, et une erreur ne fait jamais planter l'assistant.

---

### `app/outils/excel.py` — Tool01, l'outil Excel

**En bref :** tout ce qui concerne les fichiers Excel, avec la bibliothèque **openpyxl**.

**La fabrique (`fabrique_excel`).** C'est une fonction qui **fabrique les outils** à partir de la configuration du bloc Excel (son dossier, ses droits). Les outils fabriqués sont **enfermés dans ce dossier**. L'IA ne choisit jamais le dossier : il vient du fichier JSON. Si l'écriture n'est pas autorisée, la fabrique ne donne que les outils de lecture, et l'IA ne voit même pas les autres.

**Les 7 fonctions que l'IA peut utiliser :**

| Fonction | Modifie le fichier ? | À quoi elle sert |
|---|---|---|
| `excel_lister_feuilles` | Non | Donne la liste des feuilles et leur taille. |
| `excel_lire_plage` | Non | Lit un bloc de cellules, 500 lignes au maximum. |
| `excel_calculer` | Non | Fait des calculs **exacts** à partir des cellules. |
| `excel_ecrire_calcul` | Oui | Calcule un tableau entier **et l'écrit directement**, trié et classé. |
| `excel_ecrire_cellules` | Oui | Écrit des valeurs dans des cellules. |
| `excel_ajouter_feuille` | Oui | Ajoute une feuille. |
| `excel_creer_classeur` | Oui | Crée un nouveau fichier Excel (sans écraser un fichier existant). |

**Pourquoi ces deux outils de calcul ?** Nos essais l'ont montré : une IA est **mauvaise en calcul**. La première fois, elle a calculé de tête, et les 25 moyennes générales étaient fausses. La deuxième fois, elle a calculé avec un outil mais a **recopié** les résultats, et a inventé un étudiant. Maintenant, l'IA donne seulement **la formule**, par exemple « 0,4 × CC + 0,6 × Examen », et **Python fait tout le reste** : calcul, tri, rangs et écriture. L'énoncé le disait d'ailleurs : « les calculs se font en Python ».

**Le calculateur sûr (`Evaluateur`).** Pour comprendre la formule envoyée par l'IA, on ne l'exécute pas comme du code, car ce serait dangereux. On la **découpe en morceaux** et on n'accepte que des nombres, `+ - * /` et quelques fonctions autorisées (`nombre`, `arrondi`, `somme`, `moyenne`…). Toute autre chose est refusée.

**Le cas « ABS ».** `nombre('Agents IA', 'D5', 0)` lit une note. Si la case contient « ABS », la valeur `0` est utilisée à la place, comme le demande la règle de la feuille Infos.

**`data_only=True` :** openpyxl **ne sait pas calculer les formules Excel**. Il lit seulement la dernière valeur enregistrée par Excel. L'IA en est prévenue.

**Un détail technique :** l'énoncé montre les cellules sous forme de dictionnaire (`{"G2": 14.5}`). Nous utilisons une liste (`[{"cellule": "G2", "valeur": 14.5}]`), parce que Gemini ne sait pas remplir correctement un dictionnaire libre.

---

### `app/outils/fichiers.py` — Tool02, l'outil Fichiers

**En bref :** gérer les fichiers d'un dossier, en restant dans le bac à sable.

| Fonction | Modifie ? | À quoi elle sert | Protection principale |
|---|---|---|---|
| `fs_lister` | Non | Liste le contenu d'un dossier | Impossible de « regarder » hors du dossier |
| `fs_lire_texte` | Non | Lit un fichier texte | 20 Ko au maximum |
| `fs_ecrire_texte` | Oui | Écrit un fichier texte | N'écrase rien sans permission |
| `fs_creer_dossier` | Oui | Crée un dossier (ex. `archives`) | — |
| `fs_deplacer` | Oui | Déplace ou renomme un fichier | Impossible de le renommer en `.exe` |
| `fs_supprimer` | Oui | Supprime un fichier | **Désactivé par défaut** |

**À retenir :** chaque outil reçoit **le minimum de droits nécessaire**. L'outil Excel ne voit que `workspace/data`, l'outil Fichiers ne voit que `workspace`.

---

### `app/outils/__init__.py` — le regroupement des deux outils

**En bref :** ce petit fichier relie le **type** d'un bloc du JSON à la fabrique qui crée ses outils :

```python
FABRIQUES = {"excel_tool": fabrique_excel, "fs_tool": fabrique_fs}
```

Pour ajouter un Tool03, il suffirait d'écrire sa fabrique et de l'ajouter ici.

---

### `app/workflow.py` — vérifier le fichier JSON

**En bref :** le fichier JSON décrit l'assistant sous forme de **blocs** (Entrée, Agent, Excel, Fichiers, Sortie) reliés par des **liens**. Ce fichier vérifie que la description est correcte, avec la bibliothèque **Pydantic**.

**Deux vérifications :**
1. **La forme** : le JSON est-il bien écrit ? Chaque type de bloc a son propre modèle. Une faute de frappe, comme `alow_write` au lieu de `allow_write`, est détectée.
2. **Le sens** (fonction `valider`) : l'assistant peut-il vraiment fonctionner ? Il faut un seul bloc Agent, avec un modèle d'IA. Chaque outil doit être branché sur l'Agent. Le dossier de chaque outil doit exister et rester dans `workspace/`. Les erreurs sont rendues **bloc par bloc**, pour pouvoir les afficher au bon endroit dans l'interface (Partie 2).

---

### `app/modeles.py` — le modèle d'IA

- **`creer_modele`** crée le modèle indiqué dans le bloc Agent : Gemini, Groq ou Ollama. **Changer d'IA = changer une ligne du JSON**, sans toucher au code.
- **`ModeleScripte`** est une **fausse IA** pour les tests. Elle donne des réponses écrites à l'avance. Les tests marchent donc sans Internet et sans clé.

---

### `app/compilateur.py` — assembler l'assistant (le cœur du projet)

**En bref :** il prend le JSON vérifié et **construit l'assistant** sous forme de **graphe** avec LangGraph. Un graphe, c'est un ensemble d'étapes reliées par des flèches, comme un organigramme.

**Le graphe de l'assistant :**

```
            ┌──────────────────────────────────────┐
            ▼                                      │
Message → modele → besoin d'un outil ? ── non → FIN │
                      │ oui                         │
                      ▼                             │
                  validation  →  outils  ───────────┘
              (pause : tu valides)  (le travail est fait)
```

- **`modele`** : Gemini réfléchit et décide quels outils utiliser. Si Gemini est surchargé (erreur 503), on **réessaie automatiquement** jusqu'à 5 fois.
- **`validation`** : avant chaque modification de fichier, le programme **se met en pause** (`interrupt()`) et attend ta réponse. Si tu refuses, l'outil n'est pas exécuté et Gemini reçoit le message « action refusée ».
- **`outils`** : les outils font le travail, puis on revient à Gemini.
- **Limite d'étapes** (`max_iterations`) : au-delà de 30 tours, l'assistant s'arrête. C'est une sécurité contre un assistant qui tournerait en rond.

**Les étapes de `compiler` :**
1. vérifier le JSON ;
2. fabriquer les outils des blocs branchés sur l'Agent ;
3. créer le modèle d'IA et lui présenter les outils ;
4. construire le graphe ;
5. l'équiper d'un **checkpointer**, une sorte de **sauvegarde automatique** à chaque étape. Sans lui, impossible de faire une pause puis de reprendre là où on s'était arrêté.

**Le journal.** Chaque utilisation d'un outil est enregistrée : quel outil, avec quoi, combien de temps, quel résultat. C'est une exigence de l'énoncé.

---

### `app/moteur.py` — faire tourner l'assistant et raconter ce qu'il fait

**En bref :** il lance le graphe et transforme chaque étape en **événement**, un petit message qui dit ce qui se passe :

| Événement | Signification |
|---|---|
| `node_start` | Une étape commence. |
| `tool_call` | L'IA demande un outil. |
| `tool_result` | L'outil a répondu. |
| `interrupt` | Pause : ta validation est attendue. |
| `message` | L'IA écrit un message. |
| `end` | C'est fini. |

C'est ce que la démo affiche dans le terminal. En Partie 2, ces mêmes événements feront **s'allumer les blocs** dans l'interface.

---

### `app/stockage.py` — la mémoire du programme

**En bref :** une petite base de données (SQLite) avec trois tables :
- les **workflows** enregistrés ;
- les **exécutions** (chaque fois qu'on lance l'assistant) ;
- le **journal** des outils.

---

### `app/config.py` — les réglages

**En bref :** il lit le fichier secret **`.env`**, qui contient la clé Gemini et n'est **jamais** mis sur Git, puis il indique où se trouvent les dossiers du projet.

---

### `app/api.py` — l'API web

**En bref :** une **API** est une porte d'entrée pour que d'autres programmes utilisent l'assistant par Internet. En Partie 2, l'interface web passera par là. Elle est faite avec **FastAPI**.

| Adresse | À quoi elle sert |
|---|---|
| `POST /workflows` | Enregistrer un workflow |
| `GET` / `PUT /workflows/{id}` | Le relire, le modifier |
| `POST /workflows/{id}/validate` | Vérifier un workflow |
| `POST /workflows/{id}/runs` | Lancer l'assistant avec un message |
| `POST /runs/{id}/decision` | Accepter ou refuser une modification |
| `GET /workflows/{id}/runs` | Voir l'historique |

On peut tout tester dans le navigateur sur `http://localhost:8000/docs`.

---

### `scripts/` et `workflows/` — la démonstration

- **`scripts/reinitialiser.py`** remet le dossier de travail à zéro. Il efface `workspace/`, puis y recopie le fichier de notes **original**, gardé à l'abri dans `fixtures/`. À lancer avant chaque démo.
- **`scripts/demo.py`** lance la démonstration dans le terminal. Il envoie la demande imposée, affiche chaque étape et te demande « Approuver ? [o/N] » avant chaque modification.
- **`workflows/wf-notes.json`** est le fichier JSON de l'assistant de la scolarité. Il contient 5 blocs, 4 liens, et les **consignes de l'IA** (le « prompt système ») : interdiction de calculer elle-même, ordre des étapes, archivage à la fin.

---

### `tests/` — les vérifications automatiques

**En bref :** 66 tests vérifient que tout fonctionne, **sans Internet** (avec la fausse IA) et sur une **copie** du fichier de notes. On les lance avec `python -m pytest`.

| Fichier de test | Ce qu'il vérifie |
|---|---|
| `test_securite.py` | 11 tentatives de sortir du dossier sont bloquées. |
| `test_excel.py` | Chaque outil Excel, et le scénario complet comparé à un calcul fait de façon indépendante. |
| `test_fichiers.py` | Chaque outil Fichiers, et 9 tentatives d'attaque. |
| `test_concurrence.py` | 15 écritures en même temps n'abîment pas le fichier. |
| `test_workflow.py` | Les erreurs du JSON sont bien détectées. |
| `test_compilateur.py` | L'assistant complet : pauses, refus, mémoire, limite d'étapes, réessai. |
| `test_api.py` | Les adresses de l'API, et le flux SSE en direct sur un vrai serveur : pause, décision, reprise, rejeu. |

---

## 3. Partie 2 : l'interface et le temps réel

### Ce qui a été ajouté au back-end

**`app/diffusion.py` — le canal d'événements.** Chaque exécution a son propre « canal » : une liste d'événements, dans l'ordre. Plusieurs lecteurs peuvent la suivre en même temps. Chacun garde sa position et attend la suite. C'est comme un fil d'actualité qu'on suit en direct.

**L'exécution tourne en arrière-plan.** `POST /workflows/{id}/runs` démarre l'agent dans un *thread* (un travail parallèle) et répond tout de suite avec le `run_id`. L'interface n'attend pas : elle s'abonne au flux.

**`GET /runs/{id}/events` — le flux SSE.** SSE (*Server-Sent Events*) est une connexion où **le serveur envoie des messages au navigateur au fur et à mesure**. Le flux :
1. renvoie d'abord les événements déjà produits ;
2. transmet ensuite les nouveaux en direct ;
3. **reste ouvert pendant une pause**. Quand tu cliques sur « Autoriser », l'agent repart et la suite arrive sur le même flux ;
4. se ferme à la fin (`end`) ou en cas d'erreur (`erreur`).

Si la connexion se coupe, le navigateur se reconnecte tout seul et indique le dernier événement reçu (`Last-Event-ID`) : le flux reprend juste après, sans doublon.

**Un détail important :** avant de publier une pause ou la fin, le serveur met d'abord à jour la base de données. Si tu cliques très vite sur « Autoriser », le serveur sait déjà qu'une décision est attendue.

**Nouvelles adresses :** `GET /workflows` (liste des workflows), `GET /dossiers` (dossiers proposés comme racine d'un outil).

### Le front-end (`frontend/`)

Il est fait avec **React** (l'interface), **Vite** (l'outil qui lance et construit le projet), **TypeScript** (JavaScript avec des types), **React Flow** (le canevas), **Zustand** (l'état partagé) et **Tailwind** (le style).

| Fichier | Rôle |
|---|---|
| `lib/types.ts` | Les types : blocs, workflow, événements, éléments de la discussion. |
| `lib/api.ts` | Les appels au back-end et l'abonnement au flux SSE (`EventSource`). |
| `lib/store.ts` | **L'état central** : blocs, liens, bloc sélectionné, erreurs, discussion, état de chaque bloc. Contient aussi les règles de connexion et `appliquerEvenement`. |
| `blocs/catalogue.ts` | Les 5 types de blocs : nom, rôle, couleur, icône, réglages par défaut. |
| `blocs/BlocNoeud.tsx` | Le dessin d'un bloc sur le canevas, avec ses poignées et son état (en cours, en attente, terminé, erreur). |
| `components/Canevas.tsx` | Le canevas React Flow : glisser-déposer, connexions, liens animés pendant l'exécution. |
| `components/Palette.tsx` | La liste des blocs à glisser. |
| `components/Inspecteur.tsx` | Le panneau de réglages du bloc sélectionné. |
| `components/Discussion.tsx` | La discussion : messages, trace des outils, **carte d'autorisation**, réponse finale. |
| `components/Historique.tsx` | La liste des exécutions passées, que l'on peut relire. |
| `components/BarreHaut.tsx` | Nom du workflow, choix d'un workflow, Importer, Exporter, Valider, Enregistrer, Exécuter. |

**Les règles de connexion (`connexionValide`)** : un outil ne peut se brancher que sur la poignée « outils » de l'Agent, l'Entrée que sur l'entrée de l'Agent, et l'Agent que sur la Sortie. Un même lien ne peut pas être créé deux fois.

**`appliquerEvenement`** transforme chaque événement reçu en changement visible :

| Événement | Ce que l'on voit |
|---|---|
| `node_start` (modele) | Le bloc Agent s'allume. |
| `tool_call` | Le bloc de l'outil s'allume ; une ligne apparaît dans la trace. |
| `tool_result` | La ligne passe en vert (ou en rouge si erreur) ; le bloc est coché. |
| `interrupt` | Le bloc passe en orange ; la carte « Autoriser cette écriture ? » apparaît. |
| `message` | Un message de l'agent s'affiche. |
| `end` | Tous les blocs sont cochés ; la réponse finale s'affiche, mise en forme. |
| `erreur` | Le message d'erreur s'affiche. |

La même fonction sert à **relire une exécution** depuis l'historique : on rejoue simplement ses événements enregistrés.

**La carte d'autorisation** ne montre pas un JSON brut : elle explique ce qui va changer. Par exemple, pour un classement : le fichier, la feuille, le tri, et la formule de chaque colonne.

**Le proxy de Vite** : en développement, l'interface appelle `/api/...` et Vite relaie vers FastAPI (port 8000). Il n'y a donc pas de souci de CORS, et le flux SSE passe tel quel.

### Ajouts pour la soutenance

| Fonction | Comment ça marche |
|---|---|
| **Tout autoriser (N)** | Chaque pause indique son **tour** (le message du modèle qui a demandé les écritures) et les écritures **restantes** de ce tour. Avec « tout autoriser », le **serveur** approuve lui-même les pauses suivantes du même tour (événement `validation_auto`), puis s'arrête au tour suivant. Le contrôle reste côté serveur : l'interface ne peut pas valider un autre tour. |
| **Icône « en attente »** | Quand une pause arrive, les appels d'outils qui attendent ta décision passent de « en cours » à « en attente ». |
| **Journal des appels d'outils** | `GET /runs/{id}/appels` lit la table `appels_outils`. L'historique affiche, pour chaque appel : l'heure, la fonction, la durée, le statut, et (en dépliant) les arguments et le résultat. |
| **Fichiers produits et aperçu** | `production.py` retrouve les fichiers écrits par une exécution, en résolvant chaque chemin avec la racine du bloc qui a écrit (comme l'outil). L'aperçu (`GET /fichiers/apercu`) lit un classeur ou un texte **en lecture seule**, et refuse tout chemin hors de `workspace/`. |
| **Supprimer un workflow** | `DELETE /workflows/{id}` supprime le workflow, ses exécutions, leur journal et leurs sauvegardes LangGraph (`delete_thread`). |
| **Modèles Gemini** | `catalogue.ts` associe chaque identifiant à son nom commercial (`gemini-3.5-flash-lite` → Gemini 3.5 Flash-Lite). Le JSON garde l'identifiant, l'interface affiche le nom. |

### Docker Compose (`docker-compose.yml`)

**En bref :** Docker emballe chaque partie du projet dans un **conteneur**, une petite machine isolée qui contient tout ce qu'il faut pour la faire tourner. **Docker Compose** lance plusieurs conteneurs ensemble avec une seule commande : `docker compose up --build`.

C'est la façon **recommandée** de lancer le projet : il suffit de Docker Desktop et de la clé Gemini dans `backend/.env`, sans installer Python ni Node. Ensuite, l'interface est sur http://localhost:8080 et l'API sur http://localhost:8000/docs. Le mode développement (`uvicorn` + `npm run dev`) sert seulement à modifier le code avec rechargement automatique.

**Ce qui se passe au lancement :**
1. Docker construit les deux images (la première fois, ou après `--build`).
2. Le conteneur `api` démarre ; son *healthcheck* interroge `/sante` jusqu'à ce que l'API réponde.
3. Seulement alors, le conteneur `front` démarre (`depends_on` avec `condition: service_healthy`) : l'interface n'appelle jamais une API pas encore prête.
4. nginx sert l'interface et relaie `/api/...` vers `api:8000`. Dans le réseau de Docker Compose, chaque service est joignable par son nom (`api`).

| Fichier | Rôle |
|---|---|
| `backend/Dockerfile` | La recette de l'image de l'API : Python 3.13, installation des dépendances, copie du code, lancement d'uvicorn. Un *healthcheck* appelle `/sante` pour savoir quand l'API est prête. |
| `frontend/Dockerfile` | En deux étapes : Node construit l'interface (`npm run build`), puis nginx sert les fichiers obtenus. |
| `frontend/nginx.conf` | nginx relaie `/api/...` vers le conteneur `api`. `proxy_buffering off` laisse passer chaque événement SSE tout de suite. |
| `.dockerignore` | Ce qu'on ne copie pas dans l'image : `.venv`, `.env`, `node_modules`… |

**La notion de volume.** Un conteneur est jetable : quand on le reconstruit, tout ce qu'il contenait disparaît. Un **volume** est un dossier qui vit **en dehors** du conteneur et qu'on « branche » dedans.
- **`./backend/workspace` → `/app/workspace`** : c'est le **dossier de travail monté en volume** demandé par l'énoncé. L'agent travaille dans le conteneur, mais les fichiers sont ceux de ton disque : tu vois `resultats.xlsx` apparaître directement dans `backend/workspace`.
- **`donnees` → `/app/var`** : un volume géré par Docker, pour les bases SQLite. Les workflows et l'historique survivent à un redémarrage.

**Pourquoi `reinitialiser.py` a changé :** avec un volume, `workspace/` est un **point de montage**, qu'on ne peut pas supprimer. Le script vide donc son contenu au lieu de supprimer le dossier (l'ancienne version échouait avec `Device or resource busy`).

---

## 4. Ce qu'on a appris en chemin

Chaque essai réel avec Gemini a fait apparaître un problème, qu'on a corrigé dans le code :

| Problème observé | Pourquoi | Solution |
|---|---|---|
| Fichier « verrouillé » | Ouvert dans Excel, ou synchronisé par OneDrive | Message clair ; fermer Excel avant la démo |
| Gemini indisponible (503) | Serveurs surchargés | Réessais automatiques |
| Arrêt après 15 étapes | Pas assez d'étapes autorisées | Limite passée à 30 |
| Fichier Excel abîmé | Plusieurs écritures en même temps | Verrous et écriture en une seule fois |
| Moyennes fausses | L'IA calculait de tête | Python calcule |
| Étudiant inventé | L'IA recopiait les résultats | Python calcule **et** écrit |

**La leçon principale :** *l'IA organise le travail, mais elle ne doit ni calculer ni recopier. Ça, c'est le travail du code.*

---

## 5. Petit lexique

| Mot | Explication simple |
|---|---|
| **Agent** | Une IA qui peut utiliser des outils, plusieurs fois de suite, jusqu'à finir sa tâche. |
| **Outil** | Une fonction Python que l'IA peut demander d'utiliser. |
| **Fabrique** | Une fonction qui crée des outils déjà réglés (dossier, droits). |
| **Bac à sable** | Le dossier dont un outil ne peut pas sortir. |
| **JSON** | Un format de texte pour décrire des données, ici la configuration de l'assistant. |
| **Pydantic** | Une bibliothèque qui vérifie que des données sont bien formées. |
| **LangChain / LangGraph** | Bibliothèques pour créer des assistants IA : LangChain pour les outils et le modèle, LangGraph pour enchaîner les étapes. |
| **Graphe** | Des étapes reliées par des flèches, comme un organigramme. |
| **`interrupt()`** | Met l'assistant en pause pour attendre une décision humaine. |
| **Checkpointer** | La sauvegarde automatique qui permet de reprendre après une pause. |
| **Prompt système** | Les consignes permanentes données à l'IA. |
| **API** | Une porte d'entrée pour utiliser le programme depuis un autre programme. |
| **venv** | Un environnement Python propre au projet, avec ses propres bibliothèques. |
| **Liste blanche** | Une liste de ce qui est autorisé ; tout le reste est interdit. |
| **Verrou** | Empêche deux opérations de modifier le même fichier en même temps. |
| **SSE** | Une connexion où le serveur envoie des événements au navigateur au fur et à mesure. |
| **React Flow** | La bibliothèque qui dessine le canevas : blocs, poignées, liens. |
| **Docker / conteneur** | Une boîte isolée qui contient un programme et tout ce qu'il lui faut pour tourner. |
| **Volume** | Un dossier qui vit en dehors du conteneur et qu'on branche dedans : ses fichiers survivent au conteneur. |
| **Healthcheck** | Une vérification régulière qui dit à Docker si un conteneur est prêt et en bonne santé. |
| **Zustand** | Une petite bibliothèque qui garde l'état de l'interface au même endroit. |
