"""
Requêtes SQL DuckDB pour les calculs hydrologiques lourds.

Ces fonctions remplacent les boucles Python/Pandas par des requêtes SQL
vectorisées, exploitant le moteur de requête columnaire de DuckDB.
"""

import duckdb
import pandas as pd
from src.config.logging_config import setup_logger

logger = setup_logger(name="db.queries")


def compute_qmm_moyen_historique(con: duckdb.DuckDBPyConnection, view_name: str = "qmm_cleaned") -> pd.DataFrame:
    """
    Calcule le QmM moyen historique (1991-2020) par station et par mois.

    Remplace la boucle station × 12 mois de l'ancienne implémentation Pandas
    par un simple GROUP BY SQL.

    :param con: La connexion DuckDB.
    :param view_name: Le nom de la vue contenant les données QmM nettoyées.
    :return: Un DataFrame avec les colonnes code_station, mois, QmM_moyenne.
    """
    query = f"""
        SELECT
            code_station,
            LPAD(CAST(MONTH(CAST(date_obs_elab AS DATE)) AS VARCHAR), 2, '0') AS mois,
            AVG(CAST(resultat_obs_elab AS DOUBLE)) AS QmM_moyenne
        FROM {view_name}
        WHERE CAST(date_obs_elab AS DATE) >= DATE '1991-01-01'
          AND CAST(date_obs_elab AS DATE) <= DATE '2020-12-31'
        GROUP BY code_station, mois
        ORDER BY code_station, mois
    """
    logger.info("Calcul du QmM moyen historique via DuckDB...")
    df_result = con.execute(query).df()
    logger.info(f"QmM moyen historique calculé : {len(df_result)} lignes.")
    return df_result


def compute_vcn3_historique(con: duckdb.DuckDBPyConnection, view_name: str = "qmnj_cleaned") -> pd.DataFrame:
    """
    Calcule la moyenne des VCN3 mensuels sur la période 1991-2020.

    Le VCN3 d'un mois est le minimum de la moyenne glissante sur 3 jours
    des débits journaliers. Cette fonction calcule :
    1. La moyenne glissante 3 jours sur l'ensemble des données (une seule passe).
    2. Le minimum de cette moyenne par (station, année, mois) → VCN3 mensuel.
    3. La moyenne des VCN3 mensuels par (station, mois) sur 1991-2020.

    Remplace la triple boucle mois × station × année de l'ancienne
    implémentation par des fenêtres SQL.

    :param con: La connexion DuckDB.
    :param view_name: Le nom de la vue contenant les données QmnJ nettoyées.
    :return: Un DataFrame avec les colonnes code_station, mois, moyenne_minimum_glissant.
    """
    query = f"""
        WITH all_data AS (
            SELECT
                code_station,
                CAST(date_obs_elab AS DATE) AS date_obs_elab,
                CAST(resultat_obs_elab AS DOUBLE) AS resultat_obs_elab
            FROM {view_name}
            WHERE CAST(date_obs_elab AS DATE) >= DATE '1990-12-01'
              AND CAST(date_obs_elab AS DATE) <= DATE '2020-12-31'
        ),
        rolling_means AS (
            SELECT
                code_station,
                date_obs_elab,
                AVG(resultat_obs_elab) OVER w AS moyenne_glissante,
                COUNT(resultat_obs_elab) OVER w AS cnt
            FROM all_data
            WHERE resultat_obs_elab IS NOT NULL
            WINDOW w AS (
                PARTITION BY code_station
                ORDER BY date_obs_elab
                RANGE BETWEEN INTERVAL 2 DAYS PRECEDING AND CURRENT ROW
            )
        ),
        vcn3_per_month AS (
            SELECT
                code_station,
                YEAR(date_obs_elab) AS annee,
                MONTH(date_obs_elab) AS mois_num,
                MIN(moyenne_glissante) AS vcn3_mensuel
            FROM rolling_means
            WHERE cnt >= 3
              AND date_obs_elab >= DATE '1991-01-01'
              AND date_obs_elab <= DATE '2020-12-31'
            GROUP BY code_station, annee, mois_num
        ),
        vcn3_historique AS (
            SELECT
                code_station,
                LPAD(CAST(mois_num AS VARCHAR), 2, '0') AS mois,
                AVG(vcn3_mensuel) AS moyenne_minimum_glissant
            FROM vcn3_per_month
            GROUP BY code_station, mois_num
        )
        SELECT * FROM vcn3_historique
        ORDER BY code_station, mois
    """
    logger.info("Calcul du VCN3 historique via DuckDB...")
    df_result = con.execute(query).df()
    logger.info(f"VCN3 historique calculé : {len(df_result)} lignes.")
    return df_result


def compute_vcn3_all_mensuel(con: duckdb.DuckDBPyConnection,
                             view_name: str = "qmnj_cleaned") -> pd.DataFrame:
    """
    Calcule le VCN3 mensuel pour TOUS les mois de 1991 à 2020 en une seule passe.

    Remplace les 360 appels individuels à compute_vcn3_mensuel par une
    unique requête avec la fenêtre SQL calculée une seule fois.

    :param con: La connexion DuckDB.
    :param view_name: Le nom de la vue contenant les données QmnJ nettoyées.
    :return: Un DataFrame avec les colonnes code_station, annee, mois, vcn3_mensuel.
    """
    query = f"""
        WITH all_data AS (
            SELECT
                code_station,
                CAST(date_obs_elab AS DATE) AS date_obs_elab,
                CAST(resultat_obs_elab AS DOUBLE) AS resultat_obs_elab
            FROM {view_name}
            WHERE CAST(date_obs_elab AS DATE) >= DATE '1990-12-01'
              AND CAST(date_obs_elab AS DATE) <= DATE '2020-12-31'
        ),
        rolling_means AS (
            SELECT
                code_station,
                date_obs_elab,
                AVG(resultat_obs_elab) OVER w AS moyenne_glissante,
                COUNT(resultat_obs_elab) OVER w AS cnt
            FROM all_data
            WHERE resultat_obs_elab IS NOT NULL
            WINDOW w AS (
                PARTITION BY code_station
                ORDER BY date_obs_elab
                RANGE BETWEEN INTERVAL 2 DAYS PRECEDING AND CURRENT ROW
            )
        )
        SELECT
            code_station,
            YEAR(date_obs_elab) AS annee,
            MONTH(date_obs_elab) AS mois,
            MIN(moyenne_glissante) AS vcn3_mensuel
        FROM rolling_means
        WHERE cnt >= 3
          AND date_obs_elab >= DATE '1991-01-01'
          AND date_obs_elab <= DATE '2020-12-31'
        GROUP BY code_station, annee, mois
        ORDER BY code_station, annee, mois
    """
    logger.info("Calcul de tous les VCN3 mensuels (1991-2020) via DuckDB...")
    df_result = con.execute(query).df()
    logger.info(f"VCN3 mensuels calculés : {len(df_result)} lignes.")
    return df_result


def compute_vcn3_mensuel(con: duckdb.DuckDBPyConnection, annee: int, mois: int,
                         view_name: str = "qmnj_cleaned") -> pd.DataFrame:
    """
    Calcule le VCN3 mensuel pour une année et un mois donnés.
    Utilise compute_vcn3_all_mensuel et filtre le résultat.

    :param con: La connexion DuckDB.
    :param view_name: Le nom de la vue contenant les données QmnJ nettoyées.
    :param annee: L'année (ex: 2023).
    :param mois: Le mois (1-12).
    :return: Un DataFrame avec les colonnes code_station, vcn3_mensuel.
    """
    df_all = compute_vcn3_all_mensuel(con, view_name)
    df_result = df_all[(df_all["annee"] == annee) & (df_all["mois"] == mois)][
        ["code_station", "vcn3_mensuel"]
    ].reset_index(drop=True)
    return df_result


def compute_vcn3_mois_toutes_annees(con: duckdb.DuckDBPyConnection, mois: int,
                                    view_name: str = "qmnj_cleaned") -> pd.DataFrame:
    """
    Calcule le VCN3 pour un mois donné sur TOUTES les années disponibles dans la vue.
    Utilisé pour trouver le VCN3 minimum historique d'un mois.

    :param con: La connexion DuckDB.
    :param mois: Le mois (1-12).
    :param view_name: Le nom de la vue contenant les données QmnJ nettoyées.
    :return: Un DataFrame avec les colonnes code_station, annee, vcn3_mensuel.
    """
    query = f"""
        WITH all_data AS (
            SELECT
                code_station,
                CAST(date_obs_elab AS DATE) AS date_obs_elab,
                CAST(resultat_obs_elab AS DOUBLE) AS resultat_obs_elab
            FROM {view_name}
            WHERE CAST(date_obs_elab AS DATE) >= DATE '1990-12-01'
        ),
        rolling_means AS (
            SELECT
                code_station,
                date_obs_elab,
                AVG(resultat_obs_elab) OVER w AS moyenne_glissante,
                COUNT(resultat_obs_elab) OVER w AS cnt
            FROM all_data
            WHERE resultat_obs_elab IS NOT NULL
            WINDOW w AS (
                PARTITION BY code_station
                ORDER BY date_obs_elab
                RANGE BETWEEN INTERVAL 2 DAYS PRECEDING AND CURRENT ROW
            )
        )
        SELECT
            code_station,
            YEAR(date_obs_elab) AS annee,
            MIN(moyenne_glissante) AS vcn3_mensuel
        FROM rolling_means
        WHERE cnt >= 3
          AND MONTH(date_obs_elab) = {mois}
          AND date_obs_elab >= DATE '1991-01-01'
        GROUP BY code_station, annee
        ORDER BY code_station, annee
    """
    logger.info(f"Calcul du VCN3 pour le mois {mois} sur toutes les années via DuckDB...")
    df_result = con.execute(query).df()
    logger.info(f"VCN3 mois {mois} calculés : {len(df_result)} lignes.")
    return df_result
