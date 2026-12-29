"""
Benchmark du pipeline MétéoFrance : identifie les étapes les plus lentes.

Usage :
    python scripts/benchmark_meteofrance.py --type meteo_sim2_MENS --start_date 2026-06 --end_date 2026-06
    python scripts/benchmark_meteofrance.py --type meteo_brut_QUOT --start_date 2026-06-01 --end_date 2026-06-30
"""

import time
import argparse
import sys
from pathlib import Path
from datetime import datetime

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.model.enums import MeteoFranceDataType, GeographicScaleClip
import src.io.download_meteoFrance as DMeteo
import src.processing.meteoFrance_aggregation_donnee as MeteoAgg
from src.processing.meteoFrance_aggregation_donnee import GroupByMethod
import src.processing.meteofrance_normale as normale
import pandas as pd


def parse_args():
    parser = argparse.ArgumentParser(description="Benchmark MétéoFrance")
    parser.add_argument("--type", choices=["meteo_brut_MENS", "meteo_sim2_MENS", "meteo_brut_QUOT", "meteo_sim2_QUOT"],
                        required=True)
    parser.add_argument("--start_date", required=True, help="AAAA-MM ou AAAA-MM-JJ")
    parser.add_argument("--end_date", required=True, help="AAAA-MM ou AAAA-MM-JJ")
    parser.add_argument("--skip_download", action="store_true", help="Ne pas inclure le téléchargement (données déjà présentes)")
    return parser.parse_args()


def main():
    args = parse_args()

    # Mapping type CLI → enum
    type_map = {
        "meteo_brut_MENS": MeteoFranceDataType.MENS,
        "meteo_sim2_MENS": MeteoFranceDataType.SIM2_MENS,
        "meteo_brut_QUOT": MeteoFranceDataType.QUOT,
        "meteo_sim2_QUOT": MeteoFranceDataType.SIM2_QUOT,
    }
    data_freq = type_map[args.type]

    # Parse dates
    if len(args.start_date) == 7:  # AAAA-MM
        start_date = datetime(int(args.start_date[:4]), int(args.start_date[5:7]), 1)
    else:
        start_date = datetime.strptime(args.start_date, "%Y-%m-%d")

    if len(args.end_date) == 7:
        end_date = datetime(int(args.end_date[:4]), int(args.end_date[5:7]), 28)
    else:
        end_date = datetime.strptime(args.end_date, "%Y-%m-%d")

    print(f"\n{'='*60}")
    print(f"BENCHMARK MÉTÉOFRANCE")
    print(f"Type : {args.type}")
    print(f"Période : {start_date} → {end_date}")
    print(f"{'='*60}\n")

    timings = {}

    # --- Étape 1 : Mise à jour de l'index (décennie → id datagouv) ---
    if not args.skip_download:
        t0 = time.perf_counter()
        DMeteo.update_decennie_to_id_datagouv(data_freq)
        timings["1. Index update (réseau)"] = time.perf_counter() - t0
    else:
        print("1. Index update : SAUTÉ (--skip_download)")

    # --- Étape 2 : Téléchargement + chargement des données ---
    t0 = time.perf_counter()
    df_raw = DMeteo.get_data_in_range(data_freq, start_date, end_date,
                                      has_index_update=False,
                                      is_data_update_allowed=not args.skip_download)
    timings["2. Download + load (réseau + disque)"] = time.perf_counter() - t0
    print(f"   → {len(df_raw)} lignes, {len(df_raw.columns)} colonnes")

    if df_raw.empty:
        print("\n⚠️  DataFrame vide, arrêt du benchmark.")
        return

    # --- Étape 3 : Agrégation par position ---
    t0 = time.perf_counter()
    df_aggregated = MeteoAgg.aggregate_range(data_freq, df_raw, GroupByMethod.BY_POSITION)
    timings["3. Agrégation par position (groupby)"] = time.perf_counter() - t0
    print(f"   → {len(df_aggregated)} lignes après agrégation")

    # --- Étape 4 : Moyenne historique (1990-2020, 31 itérations) ---
    t0 = time.perf_counter()
    df_historic = normale.get_historic_mean(data_freq, start_date, end_date)
    timings["4. Moyenne historique 1990-2020 (31× load+agg)"] = time.perf_counter() - t0
    print(f"   → {len(df_historic)} lignes (positions uniques)")

    # --- Étape 5 : Rapport à la normale ---
    t0 = time.perf_counter()
    df_rapport = normale.get_rapport_normale(data_freq, df_aggregated, start_date, end_date)
    timings["5. Rapport à la normale (merge + division)"] = time.perf_counter() - t0
    print(f"   → {len(df_rapport)} lignes")

    # --- Résumé ---
    print(f"\n{'='*60}")
    print(f"RÉSUMÉ DES TEMPS")
    print(f"{'='*60}")
    total = 0
    for step, t in timings.items():
        total += t
        bar = "█" * int(t / max(timings.values()) * 40)
        print(f"  {step:<50s} {t:8.2f}s  {bar}")
    print(f"  {'TOTAL':<50s} {total:8.2f}s")
    print(f"{'='*60}\n")

    # Identifier le goulot
    max_step = max(timings, key=timings.get)
    print(f"🐌 Goulot principal : {max_step} ({timings[max_step]:.2f}s, {timings[max_step]/total*100:.0f}% du total)")


if __name__ == "__main__":
    main()
