"""
Gestion des connexions DuckDB et création de vues sur les fichiers CSV.

DuckDB est utilisé en mode in-memory : les données restent sur disque
au format CSV, et les vues permettent de les requêter sans les charger
en mémoire côté Python.
"""

from pathlib import Path
import duckdb
from src.config.logging_config import setup_logger

logger = setup_logger(name="db.connection")


def get_connection() -> duckdb.DuckDBPyConnection:
    """
    Crée et renvoie une connexion DuckDB en mémoire.
    :return: Une connexion DuckDB prête à l'emploi.
    """
    return duckdb.connect(database=":memory:")


def create_view_from_csv_glob(con: duckdb.DuckDBPyConnection, view_name: str, csv_glob: str) -> None:
    """
    Crée une vue DuckDB sur un ensemble de fichiers CSV identifiés par un motif glob.
    DuckDB lit les CSV directement depuis le disque sans les charger en mémoire.

    :param con: La connexion DuckDB.
    :param view_name: Le nom de la vue à créer.
    :param csv_glob: Le motif glob des fichiers CSV (ex: 'output/hubeau/cleaned_data/clean-QmM-BSH001-*.csv').
    """
    # Supprimer la vue si elle existe déjà
    con.execute(f"DROP VIEW IF EXISTS {view_name}")
    con.execute(f"""
        CREATE VIEW {view_name} AS
        SELECT * FROM read_csv('{csv_glob}', header=true, auto_detect=true, union_by_name=true)
    """)
    logger.debug(f"Vue '{view_name}' créée sur : {csv_glob}")


def create_view_from_single_csv(con: duckdb.DuckDBPyConnection, view_name: str, csv_path: Path) -> None:
    """
    Crée une vue DuckDB sur un fichier CSV unique.
    :param con: La connexion DuckDB.
    :param view_name: Le nom de la vue à créer.
    :param csv_path: Le chemin vers le fichier CSV.
    """
    con.execute(f"DROP VIEW IF EXISTS {view_name}")
    con.execute(f"""
        CREATE VIEW {view_name} AS
        SELECT * FROM read_csv('{csv_path}', header=true, auto_detect=true)
    """)
    logger.debug(f"Vue '{view_name}' créée sur : {csv_path}")
