"""
Plugin Nuitka : contourner le crash du compilateur sur numpy.testing.

Problème
--------
Le compilateur Nuitka (4.5) crash sur l'appel
``importlib.metadata.distribution('numpy')`` dans
``numpy/testing/_private/utils.py`` (erreur interne :
"This statement does raise but didn't annotate an exception exit").
C'est un bug du compilateur Nuitka, pas de numpy.

Ce code n'est utilisé que par la suite de tests de numpy elle-même
(``IS_INSTALLED`` / ``IS_EDITABLE`` ne sont lus que dans ``numpy/tests/...``).
Le plugin remplace le bloc problématique par des valeurs statiques sûres :

    IS_INSTALLED = True   # numpy est bien installé via pip
    IS_EDITABLE  = False  # installation non éditable

Usage
-----
Ajouter à la commande de compilation :

    --user-plugin=scripts/nuitka_plugin_numpy_fix.py

Le plugin est idempotent : il transforme le code source en mémoire, sans
modifier le fichier numpy installé. Il survit donc aux réinstallations de
numpy (contrairement à un patch direct du fichier).
"""

import re

from nuitka.plugins.PluginBase import NuitkaPluginBase


# Marqueur peu coûteux pour détecter rapidement le module concerné.
_MARKER = "importlib.metadata.distribution('numpy')"

# Bloc à remplacer : de `try:\n    np_dist = importlib.metadata.distribution('numpy')`
# jusqu'à la ligne `        IS_INSTALLED = False` qui clôt le bloc else.
_BLOCK = re.compile(
    r"try:\n"
    r"    np_dist = importlib\.metadata\.distribution\('numpy'\)\n"
    r".*?"
    r"        IS_INSTALLED = False\n",
    re.DOTALL,
)

_REPLACEMENT = (
    "# Patché par le plugin Nuitka : importlib.metadata.distribution() crash\n"
    "# le compilateur. Ce code n'est utilisé que par la suite de tests de numpy.\n"
    "IS_INSTALLED = True\n"
    "IS_EDITABLE = False\n"
)


class NuitkaPluginNumpyTestingFix(NuitkaPluginBase):
    """Remplace le bloc importlib.metadata de numpy.testing._private.utils."""

    plugin_name = "numpy-testing-fix"
    plugin_desc = (
        "Contourne le crash du compilateur Nuitka sur "
        "importlib.metadata.distribution() dans numpy.testing._private.utils."
    )
    plugin_category = "package-support"

    def onModuleSourceCode(self, module_name, source_filename, source_code):
        # Filtrage rapide : on ne traite que le module concerné.
        if module_name != "numpy.testing._private.utils":
            return source_code
        if _MARKER not in source_code:
            return source_code

        new_source, n = _BLOCK.subn(_REPLACEMENT, source_code)
        if n == 0:
            # Le bloc n'a pas été trouvé (version de numpy différente) :
            # on laisse le code tel quel, Nuitka crashera peut-être, mais
            # c'est plus propre que de modifier aveuglément.
            return source_code

        return new_source
