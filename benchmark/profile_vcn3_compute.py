#!/usr/bin/env python3
"""
Profiling ciblé du calcul VCN3 (la boucle triple de
calcule_minimum_glissant_moyen_1991_2020).

Le calcul VCN3 complet nécessite le téléchargement de 360 mois de QmnJ
(plusieurs heures). Pour identifier les points chauds du CALCUL (pas du
téléchargement), on profile ici les fonctions internes avec des données
synthétiques réalistes :

  - get_vcn3_station_mois : appelé 12 mois x N stations x 30 ans fois
  - get_df_moyenne_glissante : appelé autant de fois (concat de 2 mois)

Usage:
    python benchmark/profile_vcn3_compute.py
"""
import cProfile
import io
import pstats
import sys
from pathlib import Path
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

# Ajouter src au path pour pouvoir importer les modules
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

import src.processing.calcul_vcn3 as vcn3  # noqa: E402


def make_synthetic_df(n_stations=5, n_days=62, seed=42):
    """Crée un DataFrame synthétique de QmnJ (données journalières).

    Format identique aux fichiers clean-QmnJ-*.csv :
    code_site, code_station, date_obs_elab, resultat_obs_elab, date_prod,
    libelle_statut, libelle_methode, libelle_qualification
    """
    rng = np.random.default_rng(seed)
    rows = []
    base_date = datetime(2020, 1, 1)
    for s in range(n_stations):
        station_code = f"U40140{s:04d}"
        site_code = f"SITE{s:04d}"
        for d in range(n_days):
            date = base_date + timedelta(days=d)
            rows.append({
                "code_site": site_code,
                "code_station": station_code,
                "date_obs_elab": date.strftime("%Y-%m-%d"),
                "resultat_obs_elab": round(float(rng.uniform(0.5, 50.0)), 3),
                "date_prod": date.strftime("%Y-%m-%d"),
                "libelle_statut": "Valide",
                "libelle_methode": "Methode",
                "libelle_qualification": "Qualif",
            })
    return pd.DataFrame(rows)


def profile_get_vcn3_station_mois(df, n_calls=2000):
    """Profile get_vcn3_station_mois appelé n_calls fois."""
    station_codes = df["code_station"].unique()
    annee, mois = 2020, 1

    def workload():
        for i in range(n_calls):
            sc = station_codes[i % len(station_codes)]
            vcn3.get_vcn3_station_mois(df, sc, annee, mois)

    profiler = cProfile.Profile()
    profiler.runcall(workload)
    return profiler


def profile_get_df_moyenne_glissante(n_calls=500):
    """Profile get_df_moyenne_glissante (concat de 2 mois) appelé n_calls fois.

    On utilise les fichiers clean réels si disponibles, sinon on saute.
    """
    # Vérifier si des fichiers clean QmnJ existent
    from src.utils import utils
    sample_months = ["2020-01", "2020-02"]
    available = all(
        utils.get_path_clean_csv("BSH001", m, "QmnJ").exists() for m in sample_months
    )
    if not available:
        return None

    def workload():
        for i in range(n_calls):
            vcn3.get_df_moyenne_glissante(sample_months[i % 2], "BSH001")

    profiler = cProfile.Profile()
    profiler.runcall(workload)
    return profiler


def show_profile(profiler, title, top_n=20):
    """Affiche le top des fonctions d'un profil."""
    stats = pstats.Stats(profiler)
    print(f"\n{'=' * 80}")
    print(f"  {title}")
    print(f"  Temps total profilé: {stats.total_tt:.2f}s")
    print(f"{'=' * 80}")
    buf = io.StringIO()
    ps = pstats.Stats(profiler, stream=buf)
    ps.sort_stats("tottime").print_stats(top_n)
    print(buf.getvalue())
    return buf.getvalue()


def main():
    print("Profiling du calcul VCN3 (données synthétiques)...")
    print("Génération du DataFrame synthétique (5 stations, 62 jours)...")
    df = make_synthetic_df(n_stations=5, n_days=62)
    print(f"DataFrame: {df.shape[0]} lignes, {df['code_station'].nunique()} stations")

    # 1. Profile get_vcn3_station_mois
    print("\nProfiling de get_vcn3_station_mois (2000 appels)...")
    prof1 = profile_get_vcn3_station_mois(df, n_calls=2000)
    text1 = show_profile(prof1, "get_vcn3_station_mois (cœur de la boucle triple)")

    # Sauvegarder le profil
    out_dir = Path(__file__).resolve().parent / "results" / "vcn3_compute_profile"
    out_dir.mkdir(parents=True, exist_ok=True)
    prof1.dump_stats(str(out_dir / "get_vcn3_station_mois.prof"))
    with open(out_dir / "get_vcn3_station_mois.txt", "w", encoding="utf-8") as f:
        f.write(text1)

    # 2. Profile get_df_moyenne_glissante (si fichiers disponibles)
    print("Profiling de get_df_moyenne_glissante (500 appels)...")
    prof2 = profile_get_df_moyenne_glissante(n_calls=500)
    if prof2 is not None:
        text2 = show_profile(prof2, "get_df_moyenne_glissante (concat de 2 mois)")
        prof2.dump_stats(str(out_dir / "get_df_moyenne_glissante.prof"))
        with open(out_dir / "get_df_moyenne_glissante.txt", "w", encoding="utf-8") as f:
            f.write(text2)
    else:
        print("  (fichiers clean QmnJ non disponibles, profil sauté)")

    print(f"\nProfils sauvegardés dans: {out_dir}")


if __name__ == "__main__":
    main()
