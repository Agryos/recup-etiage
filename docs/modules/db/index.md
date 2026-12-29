---
layout: default
title: Module DB (DuckDB)
description: "Documentation du module de requêtage DuckDB pour les calculs hydrologiques"
nav_order: 8
parent: Modules
---

# Module DB (DuckDB)

**Requêtage SQL vectorisé pour les calculs hydrologiques lourds**

Le module `src/db/` utilise [DuckDB](https://duckdb.org/) comme moteur de requête in-memory pour accélérer les calculs d'agrégation sur les données historiques. Les données restent stockées au format CSV sur disque ; DuckDB les lit directement via des vues SQL sans les charger en mémoire côté Python.

---

## Architecture

```
CSV (stockage sur disque, inchangé)
    ↓  (vues DuckDB, zéro copie)
DuckDB (moteur de requête in-memory)
    ↓  (résultats)
Pandas / NumPy (calculs statistiques, bootstrap, plotting)
    ↓
CSV (résultats, inchangé)
```

---

## Fichiers

### `src/db/connection.py`

Gestion des connexions DuckDB et création de vues sur les fichiers CSV.

#### `get_connection()`

Crée et renvoie une connexion DuckDB en mémoire.

```python
from src.db.connection import get_connection

con = get_connection()
# ... utiliser la connexion ...
con.close()
```

#### `create_view_from_csv_glob(con, view_name, csv_glob)`

Crée une vue DuckDB sur un ensemble de fichiers CSV identifiés par un motif glob.

```python
from src.db.connection import get_connection, create_view_from_csv_glob

con = get_connection()
create_view_from_csv_glob(con, "qmm_cleaned", "output/hubeau/cleaned_data/clean-QmM-BSH001-*.csv")
df = con.execute("SELECT * FROM qmm_cleaned LIMIT 10").df()
con.close()
```

#### `create_view_from_single_csv(con, view_name, csv_path)`

Crée une vue DuckDB sur un fichier CSV unique.

```python
from src.db.connection import get_connection, create_view_from_single_csv
from pathlib import Path

con = get_connection()
create_view_from_single_csv(con, "stations", Path("output/hubeau/downloaded_data/stations/stations.csv"))
con.close()
```

---

### `src/db/queries.py`

Requêtes SQL pour les calculs hydrologiques.

#### `compute_qmm_moyen_historique(con, view_name)`

Calcule le QmM moyen historique (1991-2020) par station et par mois.

Remplace l'ancienne boucle Python `station × 12 mois` par un `GROUP BY` SQL.

```python
from src.db.connection import get_connection, create_view_from_csv_glob
from src.db.queries import compute_qmm_moyen_historique

con = get_connection()
create_view_from_csv_glob(con, "qmm_cleaned", "output/hubeau/cleaned_data/clean-QmM-BSH001-*.csv")
df_moyennes = compute_qmm_moyen_historique(con, "qmm_cleaned")
con.close()
```

**Résultat** : DataFrame avec les colonnes `code_station`, `mois`, `QmM_moyenne`.

#### `compute_vcn3_historique(con, view_name)`

Calcule la moyenne des VCN3 mensuels sur la période 1991-2020.

Le VCN3 d'un mois est le minimum de la moyenne glissante sur 3 jours des débits journaliers. L'implémentation utilise des fenêtres SQL (`AVG() OVER (RANGE BETWEEN INTERVAL 2 DAYS PRECEDING AND CURRENT ROW)`) pour calculer la moyenne glissante en une seule passe sur l'ensemble des données.

```python
from src.db.connection import get_connection, create_view_from_csv_glob
from src.db.queries import compute_vcn3_historique

con = get_connection()
create_view_from_csv_glob(con, "qmnj_cleaned", "output/hubeau/cleaned_data/clean-QmnJ-BSH001-*.csv")
df_vcn3 = compute_vcn3_historique(con, "qmnj_cleaned")
con.close()
```

**Résultat** : DataFrame avec les colonnes `code_station`, `mois`, `moyenne_minimum_glissant`.

#### `compute_vcn3_mensuel(con, annee, mois, view_name)`

Calcule le VCN3 mensuel pour une année et un mois donnés.

```python
from src.db.connection import get_connection, create_view_from_csv_glob
from src.db.queries import compute_vcn3_mensuel

con = get_connection()
create_view_from_csv_glob(con, "qmnj_cleaned", "output/hubeau/cleaned_data/clean-QmnJ-BSH001-*.csv")
df_mensuel = compute_vcn3_mensuel(con, 2023, 6, "qmnj_cleaned")
con.close()
```

**Résultat** : DataFrame avec les colonnes `code_station`, `vcn3_mensuel`.

---

## Principe de la moyenne glissante en SQL

L'ancienne implémentation Pandas utilisait :

```python
df.rolling(timedelta(days=3), on="date_obs_elab", min_periods=3)["resultat_obs_elab"].mean()
```

L'équivalent DuckDB est :

```sql
AVG(resultat_obs_elab) OVER (
    PARTITION BY code_station
    ORDER BY date_obs_elab
    RANGE BETWEEN INTERVAL 2 DAYS PRECEDING AND CURRENT ROW
)
```

Avec un filtre `COUNT(...) OVER w >= 3` pour reproduire le comportement `min_periods=3`.

---

## Liens

- [calcul_hydraulicite](../processing/calcul_hydraulicite.md) — utilise `compute_qmm_moyen_historique`
- [calcul_vcn3](../processing/calcul_vcn3.md) — utilise `compute_vcn3_historique` et `compute_vcn3_mensuel`
