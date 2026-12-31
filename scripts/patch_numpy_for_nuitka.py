#!/usr/bin/env python3
"""
Patch numpy/testing/_private/utils.py pour la compilation Nuitka.

Problème : le compilateur Nuitka (4.5) crash sur l'appel
`importlib.metadata.distribution('numpy')` (ligne 76 du fichier).
C'est un bug du compilateur Nuitka, pas de numpy.

Ce code n'est utilisé que par la suite de tests de numpy elle-même
(IS_INSTALLED / IS_EDITABLE ne sont lus que dans numpy/tests/...).
On le remplace par des valeurs statiques sûres :
  - IS_INSTALLED = True  (numpy est bien installé via pip)
  - IS_EDITABLE  = False (installation non éditable)

Usage :
    python scripts/patch_numpy_for_nuitka.py

Le script est idempotent : il peut être relancé sans effet.
À relancer après toute réinstallation de numpy (pip install numpy).
"""

import re
import sys
from pathlib import Path


def find_numpy_utils() -> Path:
    """Retrouve le fichier numpy/testing/_private/utils.py dans le venv."""
    # Cherche depuis le répertoire courant vers le haut (venv/ du projet)
    here = Path(__file__).resolve().parent.parent
    candidates = [
        here / "venv" / "lib",
    ]
    for lib_dir in candidates:
        if not lib_dir.is_dir():
            continue
        for py_dir in sorted(lib_dir.glob("python*")):
            f = py_dir / "site-packages" / "numpy" / "testing" / "_private" / "utils.py"
            if f.is_file():
                return f
    raise FileNotFoundError(
        "Impossible de trouver numpy/testing/_private/utils.py dans le venv. "
        "Assure-toi que numpy est installé (pip install numpy)."
    )


# Bloc à remplacer : de `try:\n    np_dist = importlib.metadata.distribution('numpy')`
# jusqu'à la ligne `        IS_INSTALLED = False` qui clôt le bloc else.
BLOCK_PATTERN = re.compile(
    r"try:\n"
    r"    np_dist = importlib\.metadata\.distribution\('numpy'\)\n"
    r".*?"
    r"        IS_INSTALLED = False\n",
    re.DOTALL,
)

REPLACEMENT = (
    "# Patché pour Nuitka : importlib.metadata.distribution() crash le compilateur.\n"
    "# Ce code n'est utilisé que par la suite de tests de numpy elle-même.\n"
    "IS_INSTALLED = True\n"
    "IS_EDITABLE = False\n"
)

MARKER = "Patché pour Nuitka"


def main() -> None:
    path = find_numpy_utils()
    print(f"Fichier : {path}")

    content = path.read_text(encoding="utf-8")

    if MARKER in content:
        print("Déjà patché — rien à faire.")
        return

    new_content, n = BLOCK_PATTERN.subn(REPLACEMENT, content)
    if n == 0:
        print(
            "ATTENTION : le bloc à patcher n'a pas été trouvé. "
            "La version de numpy a peut-être changé. Vérifie manuellement la "
            "ligne `np_dist = importlib.metadata.distribution('numpy')`.",
            file=sys.stderr,
        )
        sys.exit(1)

    path.write_text(new_content, encoding="utf-8")
    print("Patch appliqué avec succès.")
    print("Tu peux maintenant compiler avec Nuitka.")


if __name__ == "__main__":
    main()
