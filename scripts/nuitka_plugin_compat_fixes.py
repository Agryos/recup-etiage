"""
Plugin Nuitka : contourner les bugs du compilateur sur des packages tiers.

Ce plugin corrige, en mémoire (sans modifier les fichiers installés), des
problèmes que le compilateur Nuitka (4.5) rencontre avec certains packages
tiers. Il est chargé via :

    --user-plugin=scripts/nuitka_plugin_compat_fixes.py

Corrections
-----------

1. ``numpy.testing._private.utils``
   Le compilateur Nuitka crash sur ``importlib.metadata.distribution('numpy')``
   (erreur interne : "This statement does raise but didn't annotate an
   exception exit"). C'est un bug de Nuitka, pas de numpy. Ce code n'est
   utilisé que par la suite de tests de numpy elle-même. On le remplace par
   des valeurs statiques sûres (``IS_INSTALLED = True``, ``IS_EDITABLE =
   False``).

2. ``dotenv.main`` (python-dotenv)
   ``find_dotenv`` détecte le mode compilé via ``sys.frozen``, que Nuitka ne
   set pas (contrairement à PyInstaller). Sans ça, il parcourt les frames à
   la recherche d'un ``.py``, ce qui échoue dans un binaire compilé (assert
   ``frame.f_back is not None``). On complète la détection avec le nom de
   ``sys.executable`` (un binaire Nuitka ne s'appelle pas ``python*``).

Le plugin est idempotent et ne touche que les modules concernés.
"""

import re

from nuitka.plugins.PluginBase import NuitkaPluginBase


# --- numpy.testing._private.utils -----------------------------------------

_NUMPY_MARKER = "importlib.metadata.distribution('numpy')"

_NUMPY_BLOCK = re.compile(
    r"try:\n"
    r"    np_dist = importlib\.metadata\.distribution\('numpy'\)\n"
    r".*?"
    r"        IS_INSTALLED = False\n",
    re.DOTALL,
)

_NUMPY_REPLACEMENT = (
    "# Patché par le plugin Nuitka : importlib.metadata.distribution() crash\n"
    "# le compilateur. Ce code n'est utilisé que par la suite de tests de numpy.\n"
    "IS_INSTALLED = True\n"
    "IS_EDITABLE = False\n"
)


# --- dotenv.main (python-dotenv) ------------------------------------------

_DOTENV_MARKER = (
    'if usecwd or _is_interactive() or _is_debugger() '
    'or getattr(sys, "frozen", False):'
)

_DOTENV_REPLACEMENT = (
    'if usecwd or _is_interactive() or _is_debugger() '
    'or getattr(sys, "frozen", False) '
    'or not os.path.basename(sys.executable).lower().startswith("python"):'
)


class NuitkaPluginCompatFixes(NuitkaPluginBase):
    """Corrige les bugs du compilateur Nuitka sur des packages tiers."""

    plugin_name = "compat-fixes"
    plugin_desc = (
        "Contourne les bugs du compilateur Nuitka sur des packages tiers "
        "(numpy.testing, python-dotenv)."
    )
    plugin_category = "package-support"

    def onModuleSourceCode(self, module_name, source_filename, source_code):
        if module_name == "numpy.testing._private.utils":
            return self._fix_numpy_testing(source_code)
        if module_name == "dotenv.main":
            return self._fix_dotenv(source_code)
        return source_code

    @staticmethod
    def _fix_numpy_testing(source_code):
        if _NUMPY_MARKER not in source_code:
            return source_code
        new_source, n = _NUMPY_BLOCK.subn(_NUMPY_REPLACEMENT, source_code)
        return new_source if n else source_code

    @staticmethod
    def _fix_dotenv(source_code):
        if _DOTENV_MARKER not in source_code:
            return source_code
        return source_code.replace(_DOTENV_MARKER, _DOTENV_REPLACEMENT)
