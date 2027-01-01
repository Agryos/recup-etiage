"""
Résolution des chemins et de l'exécutable de génération pour la WebUI.

La WebUI peut tourner de deux façons :

- **Mode développement** : ``python webui_main.py`` (ou ``python -m webui.app``).
  Les jobs de génération exécutent ``python main.py ...`` dans le venv.
- **Mode compilé** (PyInstaller) : un exécutable autonome. Les jobs exécutent
  l'exécutable ``main.bin`` (compilé depuis ``main.py``), placé à côté de
  l'exécutable de la WebUI.

Ce module centralise la détection du mode et la résolution des chemins, pour
que le reste du code (``app.py``, ``schema.py``) reste agnostique du mode de
lancement.
"""

import sys
from pathlib import Path
from typing import Optional, Tuple

# Noms possibles de l'exécutable de génération, dans l'ordre de préférence.
# ``main.bin`` est le nom produit par PyInstaller sur Linux/macOS ; ``main.exe``
# sur Windows ; ``main`` si l'exécutable n'a pas d'extension.
_MAIN_EXECUTABLE_NAMES = ("main.bin", "main.exe", "main")


def is_frozen() -> bool:
    """Indique si le code tourne dans un binaire compilé (PyInstaller, Nuitka, …).

    - **PyInstaller** pose ``sys.frozen``.
    - **Nuitka** (et d'autres) ne le posent pas, mais ``sys.executable`` pointe
      alors vers l'exécutable de l'application (ex. ``webui_main.bin``) et non
      vers un interpréteur Python. On s'en sert donc comme second indicateur.

    :return: ``True`` si l'application est compilée, ``False`` en mode dev.
    """
    if getattr(sys, "frozen", False):
        return True
    # Nuitka et autres : sys.executable est l'exécutable de l'app, pas un python.
    exe_name = Path(sys.executable).name.lower()
    return not exe_name.startswith("python")


def get_base_dir() -> Path:
    """Dossier de référence des ressources de la WebUI.

    - Mode compilé : le dossier contenant l'exécutable (les ressources
      embarquées y sont extraites, et ``main.bin`` est placé à côté).
    - Mode développement : la racine du projet.

    :return: le dossier de référence.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def get_static_dir() -> Path:
    """Dossier des fichiers statiques (HTML/CSS/JS).

    Retourne le premier emplacement existant parmi les candidats :

    - ``sys._MEIPASS/webui/static`` : fichiers embarqués via ``--add-data``
      (mode compilé) ;
    - ``<base>/webui/static`` : dossier placé à côté de l'exécutable ;
    - ``webui/static`` relatif au module : mode développement.

    Si aucun emplacement n'existe, retourne le premier candidat, pour que le
    message d'erreur au démarrage pointe sur un chemin cohérent.

    :return: le chemin du dossier statique.
    """
    candidats: list[Path] = []
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidats.append(Path(meipass) / "webui" / "static")
        candidats.append(get_base_dir() / "webui" / "static")
    candidats.append(Path(__file__).resolve().parent / "static")

    for candidat in candidats:
        if candidat.is_dir():
            return candidat
    return candidats[0]


def get_main_runner() -> Tuple[str, Optional[str]]:
    """Retourne le couple ``(exécutable, script)`` pour lancer la génération.

    - Mode développement : ``(sys.executable, "main.py")`` — on relance
      l'interpréteur du serveur sur le script principal.
    - Mode compilé : ``(chemin/main.bin, None)`` — l'exécutable de génération
      est autonome, il n'y a pas de script à lui passer.

    :return: le couple (exécutable, script).
    :raises FileNotFoundError: si l'exécutable de génération est introuvable
        en mode compilé.
    """
    if not is_frozen():
        return sys.executable, "main.py"

    base = get_base_dir()
    for name in _MAIN_EXECUTABLE_NAMES:
        candidate = base / name
        if candidate.exists():
            return str(candidate), None

    raise FileNotFoundError(
        "Exécutable de génération introuvable. Compilez main.py avec "
        f"PyInstaller et placez main.bin à côté de l'exécutable de la WebUI "
        f"(dossier recherché : {base})."
    )
