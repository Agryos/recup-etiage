"""
Vérification de mise à jour via les releases GitHub.

Au démarrage, compare la version locale avec la dernière release stable
de Agryos/recup-etiage. Si une version plus récente existe, émet un warning.
Silencieux en cas d'erreur réseau ou d'absence de release.
"""

import requests
from packaging.version import Version, InvalidVersion
from src.config.logging_config import setup_logger
from src.config.version import VERSION

logger = setup_logger(name="version_check")

REPO = "Agryos/recup-etiage"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
TIMEOUT = 5  # secondes


def check_update() -> None:
    """
    Vérifie si une release plus récente est disponible sur GitHub.
    Émet un warning si le projet n'est pas à jour.
    Silencieux en cas d'erreur (pas de réseau, pas de release, etc.).
    """
    try:
        r = requests.get(API_URL, timeout=TIMEOUT)
        if r.status_code != 200:
            return

        release = r.json()

        # Ignorer les pré-releases
        if release.get("prerelease", False):
            return

        latest_tag = release.get("tag_name", "").lstrip("v")
        if not latest_tag:
            return

        # Comparer les versions (semver)
        try:
            local_v = Version(VERSION)
            latest_v = Version(latest_tag)
        except InvalidVersion:
            return

        if local_v < latest_v:
            logger.warning(
                f"Mise à jour disponible : v{latest_v} "
                f"(version actuelle : v{local_v}). "
                f"Nouveautés : {release.get('html_url', '')}"
            )

    except (requests.RequestException, Exception):
        # Silencieux : pas de réseau, timeout, etc.
        pass
