"""
Tests unitaires pour le module src/db/ (DuckDB).

Ces tests créent des fichiers CSV temporaires et vérifient que les
requêtes DuckDB produisent les résultats attendus.
"""

import pytest
import sys
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

import duckdb
from src.db.connection import get_connection, create_view_from_csv_glob, create_view_from_single_csv
from src.db.queries import compute_qmm_moyen_historique, compute_vcn3_historique, compute_vcn3_mensuel


@pytest.fixture
def duckdb_con():
    """Crée une connexion DuckDB pour les tests."""
    con = get_connection()
    yield con
    con.close()


@pytest.fixture
def qmm_csv_file(temp_dir):
    """
    Crée un fichier CSV QmM nettoyé avec des données de test.
    2 stations, 3 années (1991-1993), 12 mois chacune.
    """
    rows = []
    for annee in [1991, 1992, 1993]:
        for mois in range(1, 13):
            for station in ["S1", "S2"]:
                # Valeur déterministe : station S1 = 10 + mois, S2 = 20 + mois
                base = 10 if station == "S1" else 20
                rows.append({
                    "code_station": station,
                    "date_obs_elab": f"{annee}-{mois:02d}-01",
                    "resultat_obs_elab": base + mois,
                    "code_site": f"Site_{station}",
                })
    df = pd.DataFrame(rows)
    csv_path = temp_dir / "clean-QmM-TEST-1991-01.csv"
    df.to_csv(csv_path, index=False)
    return csv_path


@pytest.fixture
def qmnj_csv_file(temp_dir):
    """
    Crée un fichier CSV QmnJ nettoyé avec des données de test.
    1 station, données journalières sur 2 mois (déc 1990 + jan 1991).
    """
    rows = []
    station = "S1"
    # Décembre 1990 (pour la fenêtre glissante du 1er janvier)
    for jour in range(28, 32):
        rows.append({
            "code_station": station,
            "date_obs_elab": f"1990-12-{jour:02d}",
            "resultat_obs_elab": 5.0 + jour * 0.1,
            "code_site": "Site_S1",
        })
    # Janvier 1991
    for jour in range(1, 32):
        rows.append({
            "code_station": station,
            "date_obs_elab": f"1991-01-{jour:02d}",
            "resultat_obs_elab": 10.0 + jour * 0.1,
            "code_site": "Site_S1",
        })
    df = pd.DataFrame(rows)
    csv_path = temp_dir / "clean-QmnJ-TEST-1991-01.csv"
    df.to_csv(csv_path, index=False)
    return csv_path


class TestConnection:
    """Tests pour connection.py"""

    def test_get_connection(self):
        """get_connection doit renvoyer une connexion DuckDB fonctionnelle."""
        con = get_connection()
        result = con.execute("SELECT 1 + 1").fetchone()
        assert result == (2,)
        con.close()

    def test_create_view_from_single_csv(self, duckdb_con, temp_dir):
        """create_view_from_single_csv doit créer une vue lisible."""
        df = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
        csv_path = temp_dir / "test.csv"
        df.to_csv(csv_path, index=False)

        create_view_from_single_csv(duckdb_con, "test_view", csv_path)
        result = duckdb_con.execute("SELECT COUNT(*) FROM test_view").fetchone()
        assert result == (3,)

    def test_create_view_from_csv_glob(self, duckdb_con, temp_dir):
        """create_view_from_csv_glob doit lire plusieurs fichiers CSV."""
        df1 = pd.DataFrame({"code_station": ["S1"], "val": [1.0]})
        df2 = pd.DataFrame({"code_station": ["S2"], "val": [2.0]})
        (temp_dir / "data-1.csv").write_text(df1.to_csv(index=False))
        (temp_dir / "data-2.csv").write_text(df2.to_csv(index=False))

        csv_glob = str(temp_dir / "data-*.csv")
        create_view_from_csv_glob(duckdb_con, "glob_view", csv_glob)
        result = duckdb_con.execute("SELECT COUNT(*) FROM glob_view").fetchone()
        assert result == (2,)


class TestComputeQmmMoyen:
    """Tests pour compute_qmm_moyen_historique"""

    def test_qmm_moyen_basique(self, duckdb_con, qmm_csv_file):
        """Le QmM moyen doit être la moyenne des valeurs sur 3 ans."""
        create_view_from_single_csv(duckdb_con, "qmm_cleaned", qmm_csv_file)
        result = compute_qmm_moyen_historique(duckdb_con, "qmm_cleaned")

        assert isinstance(result, pd.DataFrame)
        assert "code_station" in result.columns
        assert "mois" in result.columns
        assert "QmM_moyenne" in result.columns

        # Station S1, mois 01 : valeurs 11, 11, 11 → moyenne 11
        s1_mois01 = result[(result["code_station"] == "S1") & (result["mois"] == "01")]
        assert len(s1_mois01) == 1
        assert abs(s1_mois01["QmM_moyenne"].iloc[0] - 11.0) < 0.01

        # Station S2, mois 06 : valeurs 26, 26, 26 → moyenne 26
        s2_mois06 = result[(result["code_station"] == "S2") & (result["mois"] == "06")]
        assert len(s2_mois06) == 1
        assert abs(s2_mois06["QmM_moyenne"].iloc[0] - 26.0) < 0.01

    def test_qmm_moyen_nombre_lignes(self, duckdb_con, qmm_csv_file):
        """2 stations × 12 mois = 24 lignes."""
        create_view_from_single_csv(duckdb_con, "qmm_cleaned", qmm_csv_file)
        result = compute_qmm_moyen_historique(duckdb_con, "qmm_cleaned")
        assert len(result) == 24


class TestComputeVcn3:
    """Tests pour compute_vcn3_historique et compute_vcn3_mensuel"""

    def test_vcn3_mensuel_basique(self, duckdb_con, qmnj_csv_file):
        """Le VCN3 mensuel doit être le minimum de la moyenne glissante 3 jours."""
        create_view_from_single_csv(duckdb_con, "qmnj_cleaned", qmnj_csv_file)
        result = compute_vcn3_mensuel(duckdb_con, 1991, 1, "qmnj_cleaned")

        assert isinstance(result, pd.DataFrame)
        assert "code_station" in result.columns
        assert "vcn3_mensuel" in result.columns
        assert len(result) == 1
        assert result["code_station"].iloc[0] == "S1"

        # La moyenne glissante 3 jours en janvier commence au 1er janvier.
        # Les valeurs augmentent linéairement, donc le minimum est au début du mois.
        # Jour 1 : mean(Dec30, Dec31, Jan1) = mean(5.0+30*0.1, 5.0+31*0.1, 10.0+1*0.1)
        #        = mean(8.0, 8.1, 10.1) = 8.733...
        vcn3_val = result["vcn3_mensuel"].iloc[0]
        assert vcn3_val > 0
        # Le VCN3 doit être inférieur à la valeur du milieu du mois
        assert vcn3_val < 15.0

    def test_vcn3_historique_structure(self, duckdb_con, qmnj_csv_file):
        """Le VCN3 historique doit avoir la bonne structure."""
        create_view_from_single_csv(duckdb_con, "qmnj_cleaned", qmnj_csv_file)
        result = compute_vcn3_historique(duckdb_con, "qmnj_cleaned")

        assert isinstance(result, pd.DataFrame)
        assert "code_station" in result.columns
        assert "mois" in result.columns
        assert "moyenne_minimum_glissant" in result.columns

        # Avec seulement janvier 1991 dans les données, on doit avoir 1 ligne
        # (mois 01 uniquement, car les autres mois n'ont pas de données)
        assert len(result) >= 1
        assert result["code_station"].iloc[0] == "S1"

    def test_vcn3_mensuel_vide(self, duckdb_con, qmnj_csv_file):
        """Un mois sans données doit renvoyer un DataFrame vide."""
        create_view_from_single_csv(duckdb_con, "qmnj_cleaned", qmnj_csv_file)
        # Février 1991 n'a pas de données dans notre fixture
        result = compute_vcn3_mensuel(duckdb_con, 1991, 2, "qmnj_cleaned")
        assert len(result) == 0
