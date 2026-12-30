"""
Point d'entrée unique de la WebUI de Recup-Etiage.

Ce fichier est le point d'entrée de la WebUI, utilisable de deux façons :

- **Mode développement** : ``python webui_main.py`` (dans le venv).
- **Mode compilé** : compilé avec PyInstaller en un exécutable autonome
  (voir ``webui/README.md`` pour la commande exacte).

En mode compilé, la WebUI sert l'interface et l'API, et délègue les jobs de
génération à l'exécutable ``main.bin`` (compilé depuis ``main.py``), qui doit
être placé à côté de l'exécutable de la WebUI.

Options de lancement (variables d'environnement) :
- ``WEBUI_HOST`` : interface d'écoute (défaut ``127.0.0.1``).
- ``WEBUI_PORT`` : port d'écoute (défaut ``8000``).
"""

import os
import sys

from src.config.logging_config import setup_logger, suppress_noisy_loggers
from src.config.paths import OUTPUT_DIR
from webui.app import app
from webui.runner import get_main_runner, get_static_dir, is_frozen

logger = setup_logger(name="webui_main", log_file=OUTPUT_DIR / "logs" / "webui.log")


def _check_static_dir() -> None:
    """Vérifie que l'interface web est bien présente, sinon erreur claire.

    En mode compilé, les fichiers statiques doivent être embarqués à la
    compilation (``--add-data``) ou placés à côté de l'exécutable. S'ils sont
    absents, on arrête le démarrage avec un message actionnable plutôt qu'un
    traceback opaque (ou un serveur qui démarre avec un frontend cassé).
    """
    index = get_static_dir() / "index.html"
    if index.is_file():
        return
    logger.error(f"Interface web introuvable : {index} n'existe pas.")
    logger.error(
        "À la compilation, embarquez les fichiers statiques avec "
        '--add-data "webui/static:webui/static" (séparateur ";" sous Windows), '
        "ou placez le dossier webui/static à côté de l'exécutable."
    )
    sys.exit(1)


def _check_generation_executable() -> None:
    """Vérifie, en mode compilé, que l'exécutable de génération est présent.

    En mode développement, les jobs relancent ``python main.py`` : rien à
    vérifier. En mode compilé, ils relancent ``main.bin`` : on s'assure qu'il
    est bien placé à côté de l'exécutable, sinon on avertit (les jobs
    échoueraient sinon, avec un message lisible côté API).
    """
    if not is_frozen():
        return
    try:
        executable, _ = get_main_runner()
        logger.info(f"Exécutable de génération : {executable}")
    except FileNotFoundError as exc:
        logger.warning(str(exc))


def main() -> None:
    """Lance le serveur WebUI."""
    suppress_noisy_loggers()
    _check_static_dir()
    _check_generation_executable()

    host = os.environ.get("WEBUI_HOST", "127.0.0.1")
    port = int(os.environ.get("WEBUI_PORT", "8000"))

    logger.info(f"Lancement de la WebUI sur http://{host}:{port} ...")
    logger.info("Appuyez sur Ctrl+C pour arrêter.")

    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
