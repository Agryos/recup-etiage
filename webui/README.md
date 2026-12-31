# WebUI de Recup-Etiage

Interface web pour lancer les scripts de génération de cartes hydrologiques et
météorologiques. Elle reprend **les mêmes fonctionnalités que le mode interactif
et le mode CLI** :

- Les 6 entrées du menu interactif (hydraulicité, VCN3, les deux, Météo France,
  ONDE, stations et sites).
- L'ensemble des options du mode CLI (dates, réseau SANDRE, échelle
  géographique, code de zone, agrégation, graphiques, mise à jour des données…).

Chaque génération est exécutée en **sous-processus** (`python main.py ...` en
mode développement, `main.bin` en mode compilé), ce qui garantit un
comportement strictement identique au mode CLI, une isolation complète (un
plantage ne fait pas tomber le serveur) et une annulation simple.

## Ce que l'application permet

La WebUI permet de lancer, depuis un navigateur, les 6 types de génération du
programme. Chaque type produit des fichiers **GeoJSON** (compatibles QGIS),
souvent accompagnés d'une **carte PNG** et d'un **CSV**, écrits dans `output/`.

| Type | Ce que ça calcule / récupère | Période | Principales sorties |
|------|------------------------------|---------|---------------------|
| **Hydraulicité** | Niveau d'eau par rapport à la normale (1991-2020) | 1 mois | `QGIS/hydraulicite/*.geojson` + `.png` + `hydraulicite/*.csv` |
| **VCN3 / Périodes de retour** | Étiage : VCN3, période de retour, fréquence de non-dépassement | 1 mois | `VCN3/` (analyse, moyenne historique, graphiques par station) |
| **Hydraulicité + VCN3** | Les deux cartes ci-dessus, exécutées l'une après l'autre | 1 mois | les deux ensembles |
| **Météo France** | Données météo brutes ou SIM2 (SPI, SSWI, précipitations, évapotranspiration…) | intervalle | `QGIS/meteoFrance/` (GeoJSON + PNG + CSV par période) |
| **ONDE** | Écoulements des cours d'eau (campagnes usuelles ou toutes) | 1 mois | `onde/BSH_YYYY-MM/` (GeoJSON + PNG + CSV par zone) |
| **Stations et sites** | Liste de référence des stations et sites | — | `QGIS/stations/` + `QGIS/sites/` (GeoJSON + CSV) |

### Paramètres disponibles

| Paramètre | S'applique à | Valeurs / format | Défaut |
|-----------|-------------|------------------|--------|
| Mois / dates | tous | `AAAA-MM` (cartes mensuelles) ou `AAAA-MM-JJ` (météo quotidienne) | mois précédent |
| Réseau SANDRE | hydraulicité, VCN3, stations-sites | `BSH001`, `custom` | `BSH001` |
| Fréquence météo | météo | `MENS` (mensuelle), `QUOT` (quotidienne) | `QUOT` |
| Source météo | météo | `brut` (brutes), `sim2` (grille 8×8 km) | `sim2` |
| Échelle géographique | météo, ONDE | `NATIONAL`, `BASSIN`, `REGION_ADMINISTRATIVE`, `DEPARTEMENT_ADMINISTRATIF`, `REGION_BASSIN`, `DEPARTEMENT_BASSIN`, `ECOREGION_HYDROLOGIQUE` | `BASSIN` |
| Code de zone | ONDE | ex. `06` (Rhône-Méditerranée), `84` (Auvergne-Rhône-Alpes), `69` (Rhône) | selon l'échelle |
| Campagne ONDE | ONDE | `ALL` (usuelle + complémentaire), `USUELLE` | `ALL` |
| Graphiques VCN3 | VCN3 | coché / non coché | non |
| Agrégation météo | météo | coché (somme sur la période) / non (jour par jour) | coché |
| Mise à jour des données | météo | coché / non coché | non |

> Les valeurs par défaut sont identiques à celles du mode CLI et du mode
> interactif. Le formulaire s'adapte automatiquement au type choisi : seuls les
> champs pertinents s'affichent.

## Architecture

```
webui/
├── __init__.py
├── app.py              # Application FastAPI (routes API + flux SSE)
├── job_manager.py      # Gestion des jobs (sous-processus + capture des logs)
├── runner.py           # Détection du mode (dev/compilé) + résolution des chemins
├── schema.py           # Types de génération + construction des commandes CLI
├── static/
│   ├── index.html      # Page unique (structure)
│   ├── style.css       # Styles
│   └── app.js          # Logique frontend (vanilla JS, sans build)
└── README.md

webui_main.py           # Point d'entrée unique (dev + compilable PyInstaller)
```

- **Backend** : FastAPI. Sert l'interface, expose l'API REST et diffuse les
  logs en temps réel via **SSE** (Server-Sent Events).
- **Frontend** : HTML/CSS/JS vanilla, aucune étape de build.
- **Exécution** : chaque job lance `python main.py --type ...` en
  sous-processus (ou `main.bin --type ...` en mode compilé), dans le même
  environnement que le serveur.

## Comprendre le code

### Rôle de chaque fichier

| Fichier | Rôle |
|---------|------|
| `webui_main.py` | **Point d'entrée unique** (à la racine du projet). Lance le serveur ; c'est lui qui est compilé en exécutable. |
| `app.py` | Application FastAPI. Sert la page, expose les routes API (`/api/types`, `/api/jobs`, …) et le flux SSE des logs. Ne contient **aucune** logique métier de génération. |
| `job_manager.py` | Classe `Job` (état + logs d'une tâche) et `JobManager` (création, suivi, annulation). Lance les commandes en sous-processus et capture leur sortie ligne à ligne. |
| `runner.py` | Détecte le mode (développement / compilé) et résout les chemins : dossier statique et exécutable de génération (`python main.py` en dev, `main.bin` en compilé). |
| `schema.py` | **Source de vérité** : décrit les 6 types (champs + valeurs par défaut) et traduit les valeurs du formulaire en arguments CLI (`build_commands`). |
| `static/index.html` | Structure de la page : formulaire + onglets Logs/Jobs. |
| `static/app.js` | Logique frontend : charge le schéma, rend le formulaire dynamique, lance les jobs, lit le flux SSE, gère les onglets. |
| `static/style.css` | Apparence (thème sombre). |

### Cycle de vie d'un job

```
pending ──▶ running ──▶ completed
                  ├──▶ failed      (code de retour non nul)
                  └──▶ cancelled   (annulé par l'utilisateur)
```

- **pending** : job créé, sous-processus pas encore démarré.
- **running** : sous-processus `main.py` en cours d'exécution.
- **completed** : toutes les commandes se sont terminées avec le code 0.
- **failed** : une commande a renvoyé un code non nul (le job s'arrête).
- **cancelled** : l'utilisateur a annulé (le processus est tué).

### Flux de données (depuis le clic sur « Lancer »)

```
[Formulaire] ──POST /api/jobs {type, params}──▶ [app.py]
                                                    │
                              build_commands(type, params)   ← schema.py
                                                    │
                              job_manager.create_job(cmds)   ← job_manager.py
                                                    │
                              subprocess : python main.py --type …
                                                    │
                              (sortie capturée ligne à ligne → job.logs)
                                                    │
[app.js] ──EventSource /api/jobs/{id}/events──▶ [app.py] ──SSE──▶ [console de logs]
```

1. Le frontend collecte les valeurs du formulaire et envoie `POST /api/jobs`.
2. `app.py` valide le type, appelle `build_commands()` pour obtenir la liste des
   commandes CLI.
3. `job_manager.create_job()` démarre un thread qui exécute les commandes en
   sous-processus et capture leur sortie.
4. Le frontend ouvre un flux SSE sur `/api/jobs/{id}/events` et affiche les
   logs au fur et à mesure.
5. À la fin, un événement de statut est émis ; le frontend met à jour l'onglet
   *Jobs*.

### Choix de conception

- **Sous-processus plutôt qu'appel direct de `main()`** : comportement
  strictement identique au mode CLI, isolation (un plantage ne fait pas tomber
  le serveur), annulation triviale (on tue le processus).
- **SSE plutôt que WebSocket** : le flux de logs est unidirectionnel
  (serveur → client) ; SSE est plus simple et suffit.
- **Vanilla JS sans build** : pas d'outillage, lisible, facile à maintenir.
- **`schema.py` comme source de vérité** : le formulaire et la construction des
  commandes CLI partagent la même définition des types — ajouter un type ne
  demande de toucher qu'à ce fichier.

### Ajouter un nouveau type de génération

1. Dans `schema.py`, ajoutez une entrée dans `build_types_schema()` (label,
   description, champs).
2. Dans `build_commands()`, ajoutez une branche qui traduit les paramètres en
   arguments CLI.
3. C'est tout : le formulaire s'adapte automatiquement (il est rendu depuis le
   schéma) et le job est lancé comme les autres.

## Installation

La WebUI s'appuie sur les dépendances du projet, déjà incluses dans
`requirements.txt` (`fastapi`, `uvicorn`). Installez-les normalement :

```bash
# Linux / macOS
pip install -r requirements.txt

# Windows (venv)
.\venv\Scripts\pip.exe install -r requirements.txt
```

## Lancement

Le point d'entrée unique de la WebUI est **`webui_main.py`** (à la racine du
projet). Depuis la racine du projet, dans le venv :

```bash
python webui_main.py
```

Ou via les scripts fournis :

- **Linux / macOS** : `./run_webui.sh`
- **Windows** : double-cliquer sur `run_webui.bat`

Puis ouvrez **http://127.0.0.1:8000** dans votre navigateur.

> `python -m webui.app` fonctionne toujours (mode développement), mais
> `webui_main.py` est le point d'entrée recommandé : c'est lui qui est compilé
> en exécutable (voir plus bas).

### Options de lancement

| Variable | Défaut | Description |
|----------|--------|-------------|
| `WEBUI_HOST` | `127.0.0.1` | Interface d'écoute |
| `WEBUI_PORT` | `8000` | Port d'écoute |

Exemple : `WEBUI_PORT=9000 python webui_main.py`

> Le serveur écoute par défaut sur `127.0.0.1` (machine locale uniquement).
> Pour l'exposer au réseau, passez `WEBUI_HOST=0.0.0.0` — à faire uniquement
> sur un réseau de confiance, l'API ne comporte pas d'authentification.

## Compilation en exécutable

`webui_main.py` est conçu pour être compilé en un exécutable autonome, sans
Python installé sur la machine cible. Deux outils sont supportés : **Nuitka**
et **PyInstaller**.

### Principe

La WebUI sert l'interface et l'API, et délègue les jobs de génération à un
**second exécutable** `main.bin` (compilé depuis `main.py`). Les deux
exécutables doivent être placés **dans le même dossier** :

```
webui_main.dist/
├── webui_main.bin   # exécutable de la WebUI (serveur)
├── main.bin         # exécutable de génération (compilé depuis main.py)
├── webui/static/    # interface embarquée (HTML/CSS/JS)
└── ...              # dépendances embarquées
```

En mode compilé, la WebUI détecte automatiquement qu'elle est compilée
(`sys.frozen` sous PyInstaller, ou `sys.executable` pointant vers un binaire
non-Python sous Nuitka) et :
- sert les fichiers statiques depuis le dossier de l'exécutable ;
- lance les jobs avec `main.bin` au lieu de `python main.py`.

### Avec Nuitka

> **Note plugins tiers** : le compilateur Nuitka (4.5) bute sur certains
> packages tiers. Le plugin `scripts/nuitka_plugin_compat_fixes.py` les corrige
> **en mémoire** (sans toucher aux fichiers installés). Corrections :
> `numpy.testing._private.utils` (crash du compilateur sur
> `importlib.metadata.distribution()`) et `dotenv.main` (python-dotenv ne
> détecte pas le mode compilé, Nuitka ne set pas `sys.frozen`).

1. **Compiler `main.py`** (si ce n'est pas déjà fait) :

   ```bash
   python -m nuitka main.py --mode=standalone \
       --include-package=src \
       --include-package=rasterio \
       --disable-plugins=anti-bloat \
       --enable-plugin=tk-inter \
       --user-plugin=scripts/nuitka_plugin_compat_fixes.py
   ```

   `--include-package=src` bundle le package local (namespace package),
   `--include-package=rasterio` force l'inclusion de tous les modules Python de
   `rasterio` (beaucoup sont importés par ses C extensions, dans des `.pyx` que
   Nuitka ne parse pas), `--disable-plugins=anti-bloat` inclut tous les modules
   (pandas, matplotlib, …), et `--user-plugin=...` corrige les bugs Nuitka sur
   les packages tiers (voir note ci-dessus).

   > **Fallback** : si le plugin ne fonctionne pas, patcher le fichier numpy :
   > `python scripts/patch_numpy_for_nuitka.py` (idempotent, à relancer après
   > chaque `pip install numpy`).

2. **Compiler la WebUI** (depuis la racine du projet, dans le venv) :

   ```bash
   python -m nuitka webui_main.py --mode=standalone \
       --include-data-dir=webui/static=webui/static
   ```

   `--include-data-dir=webui/static=webui/static` embarque l'interface
   (HTML/CSS/JS) dans le dossier de sortie.

3. **Assembler le dossier** : dans `webui_main.dist/`, placer `main.bin`
   (et ses dépendances) **à côté** de `webui_main.bin`.

4. **Lancer** `webui_main.dist/webui_main.bin`, puis ouvrir
   **http://127.0.0.1:8000**.

### Avec PyInstaller

1. **Compiler `main.py`** :

   ```bash
   pyinstaller --onedir --name main main.py
   ```

2. **Compiler la WebUI** :

   ```bash
   # Linux / macOS (séparateur de --add-data : :)
   pyinstaller --onedir --name webui_main \
       --add-data "webui/static:webui/static" \
       webui_main.py

   # Windows (séparateur de --add-data : ;)
   pyinstaller --onedir --name webui_main ^
       --add-data "webui/static;webui/static" ^
       webui_main.py
   ```

3. **Assembler le dossier** : dans le dossier de sortie, placer `main.bin`
   (et son dossier de dépendances) **à côté** de `webui_main.bin`.

4. **Lancer** `webui_main.bin`, puis ouvrir **http://127.0.0.1:8000**.

### Vérification

Au démarrage, la WebUI loggue l'exécutable de génération qu'elle a trouvé :

```
... - webui_main - INFO - Exécutable de génération : /chemin/main.bin
```

Si `main.bin` est absent, un avertissement est émis et les jobs renvoient une
erreur lisible (HTTP 500) au lieu de planter le serveur. Si l'interface
(`webui/static/index.html`) est absente, le démarrage s'arrête avec un message
clair.

> **Note** : les chemins de sortie (`output/`, `data/`) de `main.bin` sont
> déterminés par la compilation de `main.py` (voir `src/config/paths.py`).
> Pensez à vérifier où `main.bin` écrit ses résultats une fois compilé.

## Utilisation

1. **Choisissez le type de génération** (menu déroulant).
2. **Renseignez les paramètres** : les champs s'adaptent au type choisi, avec
   les mêmes valeurs par défaut que le mode CLI/interactif.
3. **Lancez la génération**. Les logs s'affichent en direct dans l'onglet
   *Logs*.
4. **Suivez l'état** dans l'onglet *Jobs* (en cours, terminé, échec, annulé).

Les fichiers générés sont écrits dans le dossier `output/` (format GeoJSON,
compatible QGIS). Vous pouvez **annuler** un job en cours via le bouton
*Annuler*.

## Correspondance avec le mode CLI

| Type WebUI | Commande CLI équivalente |
|------------|--------------------------|
| Hydraulicité | `--type hydraulicite --start_date AAAA-MM --reseau_sandre X` |
| VCN3 | `--type vcn3 --start_date AAAA-MM --reseau_sandre X [--vcn3_graphic]` |
| Hydraulicité + VCN3 | les deux commandes ci-dessus, exécutées l'une après l'autre |
| Météo France | `--type meteo_{brut\|sim2}_{MENS\|QUOT} --start_date … --end_date … --geographic_scale … [--meteo_aggregate] [--meteo_no_update] [--meteo_no_index_update]` |
| ONDE | `--type onde_{USUELLE\|ALL} --start_date AAAA-MM --geographic_scale … [--onde_zone_code …]` |
| Stations et sites | `--type stations-sites --reseau_sandre X [--start_date AAAA-MM]` |

## API

| Méthode | Route | Description |
|---------|-------|-------------|
| `GET` | `/api/health` | État du service |
| `GET` | `/api/types` | Schéma du formulaire (types + champs) |
| `POST` | `/api/jobs` | Crée un job — corps : `{"type": …, "params": {…}}` |
| `GET` | `/api/jobs` | Liste des jobs |
| `GET` | `/api/jobs/{id}` | Statut d'un job |
| `POST` | `/api/jobs/{id}/cancel` | Annule un job |
| `GET` | `/api/jobs/{id}/events` | Flux SSE des logs d'un job |

## Sécurité

- L'API ne comporte **pas d'authentification** : elle est conçue pour un usage
  local (poste de travail / réseau interne de confiance).
