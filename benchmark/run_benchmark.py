#!/usr/bin/env python3
"""
Harnais de benchmark pour recup-etiage.

Exécute chaque commande de commande_test.txt sous cProfile, mesure le temps
réel (wall clock), et extrait les points chauds (fonctions qui consomment le
plus de temps). Les résultats sont sauvegardés dans benchmark/results/.

Usage:
    python benchmark/run_benchmark.py [OPTIONS]

Options:
    --filter REGEX      N'exécuter que les commandes matchant le regex
    --timeout N         Timeout (s) pour les commandes non-VCN3 (défaut: 900)
    --vcn3-timeout N    Timeout (s) pour les commandes VCN3 (défaut: 10800)
    --skip-vcn3         Ne pas exécuter les commandes VCN3 (lancées séparément)
    --top N             Nombre de fonctions à afficher dans le résumé (défaut: 25)
"""
import argparse
import calendar
import cProfile
import io
import json
import pstats
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# ----------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMMAND_FILE = PROJECT_ROOT / "commande_test.txt"
VENV_PYTHON = PROJECT_ROOT / "venv" / "bin" / "python"
BENCHMARK_DIR = PROJECT_ROOT / "benchmark"
RESULTS_DIR = BENCHMARK_DIR / "results"
PER_CMD_DIR = RESULTS_DIR / "per_command"


# ----------------------------------------------------------------------------
# Parsing
# ----------------------------------------------------------------------------
def get_current_month_dates():
    """Renvoie (premier_jour, dernier_jour) du mois actuel au format YYYY-MM-DD."""
    now = datetime.now()
    first_day = now.replace(day=1)
    _, last_day_num = calendar.monthrange(now.year, now.month)
    last_day = now.replace(day=last_day_num)
    return first_day.strftime("%Y-%m-%d"), last_day.strftime("%Y-%m-%d")


def parse_commands(filepath):
    """Parse le fichier de commandes, remplace les placeholders, ignore commentaires."""
    debut, fin = get_current_month_dates()
    commands = []
    with open(filepath, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            line = line.replace("[DEBUT MOIS ACTUEL]", debut)
            line = line.replace("[FIN MOIS ACTUEL]", fin)
            commands.append(line)
    return commands


def is_vcn3_command(cmd):
    """Détecte si une commande est une commande VCN3."""
    return "--type vcn3" in cmd


def command_type(cmd):
    """Extrait le type de carte (--type X)."""
    m = re.search(r"--type\s+(\S+)", cmd)
    return m.group(1) if m else "inconnu"


def slugify(cmd, idx):
    """Crée un slug court et lisible à partir de la commande."""
    ctype = command_type(cmd)
    # Extraire les paramètres clés
    parts = [ctype]
    m = re.search(r"--start_date\s+(\S+)", cmd)
    if m:
        parts.append(m.group(1))
    m = re.search(r"--end_date\s+(\S+)", cmd)
    if m:
        parts.append(m.group(1))
    m = re.search(r"--reseau_sandre\s+(\S+)", cmd)
    if m:
        parts.append(m.group(1))
    m = re.search(r"--geographic_scale\s+(\S+)", cmd)
    if m:
        parts.append(m.group(1))
    m = re.search(r"--onde_zone_code\s+(\S+)", cmd)
    if m:
        parts.append("z" + m.group(1))
    if "--meteo_aggregate" in cmd:
        parts.append("agg")
    if "--vcn3_graphic" in cmd:
        parts.append("graphic")
    slug = "_".join(parts)
    # Sanitize
    slug = re.sub(r"[^a-zA-Z0-9_-]", "_", slug)
    return f"{idx:02d}_{slug}"


# ----------------------------------------------------------------------------
# Analyse du profil
# ----------------------------------------------------------------------------
def analyze_profile(prof_file, top_n):
    """Charge un profil cProfile et extrait les fonctions les plus coûteuses.

    Renvoie un dict avec:
      - total_time: temps total du profil (s)
      - by_cumulative: top N fonctions par temps cumulé
      - by_tottime: top N fonctions par temps propre (tottime)
      - pstats_text: sortie texte pstats (top N)
    """
    if not prof_file.exists():
        return {"total_time": 0.0, "by_cumulative": [], "by_tottime": [], "pstats_text": ""}

    prof_str = str(prof_file)
    stats = pstats.Stats(prof_str)
    total_time = stats.total_tt

    # Top par temps cumulé
    buf = io.StringIO()
    ps = pstats.Stats(prof_str, stream=buf)
    ps.sort_stats("cumulative").print_stats(top_n)
    pstats_text = buf.getvalue()

    # Extraire les entrées du profil
    entries = stats.stats
    # entries: {(filename, lineno, funcname): (cc, nc, tt, ct, callers)}
    by_cumulative = []
    by_tottime = []
    for (filename, lineno, funcname), (cc, nc, tt, ct, callers) in entries.items():
        by_cumulative.append({
            "function": funcname,
            "file": filename,
            "line": lineno,
            "ncalls": nc,
            "tottime": tt,
            "cumtime": ct,
        })
        by_tottime.append({
            "function": funcname,
            "file": filename,
            "line": lineno,
            "ncalls": nc,
            "tottime": tt,
            "cumtime": ct,
        })

    by_cumulative.sort(key=lambda x: x["cumtime"], reverse=True)
    by_tottime.sort(key=lambda x: x["tottime"], reverse=True)

    return {
        "total_time": total_time,
        "by_cumulative": by_cumulative[:top_n],
        "by_tottime": by_tottime[:top_n],
        "pstats_text": pstats_text,
    }


# ----------------------------------------------------------------------------
# Exécution d'une commande
# ----------------------------------------------------------------------------
def run_one(cmd, idx, timeout, top_n):
    """Exécute une commande sous cProfile et sauvegarde les résultats."""
    slug = slugify(cmd, idx)
    out_dir = PER_CMD_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    prof_file = out_dir / "profile.prof"

    # Construire la commande cProfile: python -m cProfile -o prof main.py <args>
    # Extraire les arguments après "main.py"
    m = re.search(r"main\.py\s+(.*)$", cmd)
    args = m.group(1).split() if m else []

    cprofile_cmd = [str(VENV_PYTHON), "-m", "cProfile", "-o", str(prof_file), "main.py"] + args

    print(f"\n[{idx}] {slug}")
    print(f"    CMD: {cmd}")

    t0 = time.time()
    timed_out = False
    exit_code = -1
    stderr_tail = ""
    try:
        result = subprocess.run(
            cprofile_cmd,
            cwd=str(PROJECT_ROOT),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        exit_code = result.returncode
        stderr_tail = (result.stderr or "")[-2000:]
    except subprocess.TimeoutExpired as e:
        timed_out = True
        stderr_tail = (e.stderr or "")[-2000:] if isinstance(e.stderr, str) else ""
    elapsed = time.time() - t0

    # Analyser le profil
    profile = analyze_profile(prof_file, top_n)

    # Sauvegarder le résultat
    result_data = {
        "index": idx,
        "slug": slug,
        "cmd": cmd,
        "type": command_type(cmd),
        "is_vcn3": is_vcn3_command(cmd),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "wall_time_s": round(elapsed, 2),
        "profile_total_time_s": round(profile["total_time"], 2),
        "top_by_cumulative": profile["by_cumulative"],
        "top_by_tottime": profile["by_tottime"],
        "stderr_tail": stderr_tail,
    }

    with open(out_dir / "result.json", "w", encoding="utf-8") as f:
        json.dump(result_data, f, indent=2, ensure_ascii=False)

    # Sauvegarder le texte pstats
    with open(out_dir / "profile.txt", "w", encoding="utf-8") as f:
        f.write(f"Commande: {cmd}\n")
        f.write(f"Temps réel (wall clock): {elapsed:.2f}s\n")
        f.write(f"Temps profilé (cProfile): {profile['total_time']:.2f}s\n")
        f.write(f"Exit code: {exit_code} | Timeout: {timed_out}\n")
        f.write("\n" + "=" * 80 + "\n")
        f.write("TOP FONCTIONS PAR TEMPS CUMULÉ (cumtime)\n")
        f.write("=" * 80 + "\n")
        f.write(profile["pstats_text"])

    # Affichage
    status = "TIMEOUT" if timed_out else ("OK" if exit_code == 0 else f"ECHEC({exit_code})")
    print(f"    -> {status} | wall={elapsed:.1f}s | profil={profile['total_time']:.1f}s")
    if profile["by_cumulative"]:
        top3 = profile["by_cumulative"][:3]
        for t in top3:
            print(f"       cum {t['cumtime']:8.2f}s  {t['function']} ({t['file'].split('/')[-1]}:{t['line']})")

    return result_data


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Benchmark de recup-etiage")
    parser.add_argument("--filter", type=str, default=None, help="Regex pour filtrer les commandes")
    parser.add_argument("--timeout", type=int, default=900, help="Timeout (s) non-VCN3")
    parser.add_argument("--vcn3-timeout", type=int, default=10800, help="Timeout (s) VCN3")
    parser.add_argument("--skip-vcn3", action="store_true", help="Ne pas exécuter les commandes VCN3")
    parser.add_argument("--top", type=int, default=25, help="Nombre de fonctions dans le résumé")
    args = parser.parse_args()

    PER_CMD_DIR.mkdir(parents=True, exist_ok=True)

    commands = parse_commands(COMMAND_FILE)
    if args.filter:
        pattern = re.compile(args.filter)
        commands = [c for c in commands if pattern.search(c)]
    if args.skip_vcn3:
        commands = [c for c in commands if not is_vcn3_command(c)]

    print(f"\n{'=' * 70}")
    print(f"  BENCHMARK - {len(commands)} commande(s) à exécuter")
    print(f"  Timeout non-VCN3: {args.timeout}s | VCN3: {args.vcn3_timeout}s")
    print(f"{'=' * 70}")

    results = []
    t_start = time.time()
    for i, cmd in enumerate(commands, 1):
        timeout = args.vcn3_timeout if is_vcn3_command(cmd) else args.timeout
        r = run_one(cmd, i, timeout, args.top)
        results.append(r)

    total_elapsed = time.time() - t_start

    # Sauvegarder la liste des résultats
    summary = {
        "total_wall_time_s": round(total_elapsed, 2),
        "n_commands": len(results),
        "results": [
            {
                "index": r["index"],
                "slug": r["slug"],
                "cmd": r["cmd"],
                "type": r["type"],
                "is_vcn3": r["is_vcn3"],
                "exit_code": r["exit_code"],
                "timed_out": r["timed_out"],
                "wall_time_s": r["wall_time_s"],
            }
            for r in results
        ],
    }
    with open(RESULTS_DIR / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"\n{'=' * 70}")
    print(f"  BENCHMARK TERMINÉ en {total_elapsed:.0f}s ({len(results)} commandes)")
    print(f"  Résultats: {RESULTS_DIR}")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
