"""
Unit tests for webui/runner.py — détection du mode et résolution des chemins.

Ces tests vérifient que la WebUI résout correctement les chemins (dossier
statique, exécutable de génération) en mode développement et en mode compilé
(PyInstaller, ``sys.frozen`` simulé), sans jamais lancer de génération réelle.
"""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

# Ajoute la racine du projet au path (pour le paquet webui).
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from webui import runner

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class TestModeDeveloppement:
    """Comportement en mode développement (non gelé)."""

    def test_is_frozen_faux(self):
        assert runner.is_frozen() is False

    def test_get_base_dir_racine_projet(self):
        assert runner.get_base_dir() == PROJECT_ROOT

    def test_get_static_dir(self):
        static = runner.get_static_dir()
        assert static == PROJECT_ROOT / "webui" / "static"
        assert static.is_dir()

    def test_get_main_runner(self):
        executable, script = runner.get_main_runner()
        assert executable == sys.executable
        assert script == "main.py"


class TestModeCompile:
    """Comportement en mode compilé (PyInstaller), ``sys.frozen`` simulé."""

    def test_is_frozen_vrai(self, tmp_path):
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(tmp_path / "webui.bin")):
            assert runner.is_frozen() is True

    def test_is_frozen_nuitka(self, tmp_path):
        # Nuitka : sys.frozen absent, mais sys.executable est le binaire de
        # l'application (pas un interpréteur python) -> considéré compilé.
        exe = tmp_path / "webui_main.bin"
        with patch.object(sys, "executable", str(exe)):
            assert runner.is_frozen() is True

    def test_get_base_dir_dossier_exe(self, tmp_path):
        exe = tmp_path / "webui.bin"
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(exe)):
            assert runner.get_base_dir() == tmp_path.resolve()

    def test_get_static_dir_meipass(self, tmp_path):
        # Le dossier embarqué (via --add-data) est trouvé en premier.
        meipass = tmp_path / "_internal"
        static = meipass / "webui" / "static"
        static.mkdir(parents=True)
        exe = tmp_path / "webui.bin"
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(exe)), \
             patch.object(sys, "_MEIPASS", str(meipass), create=True):
            assert runner.get_static_dir() == static

    def test_get_static_dir_repli_dossier_exe(self, tmp_path):
        # Si le dossier embarqué est absent, on retombe sur celui à côté de l'exe.
        meipass = tmp_path / "_internal"  # pas de webui/static ici
        static = tmp_path / "webui" / "static"
        static.mkdir(parents=True)
        exe = tmp_path / "webui.bin"
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(exe)), \
             patch.object(sys, "_MEIPASS", str(meipass), create=True):
            assert runner.get_static_dir() == static.resolve()

    def test_get_main_runner_trouve_main_bin(self, tmp_path):
        exe = tmp_path / "webui.bin"
        main_bin = tmp_path / "main.bin"
        main_bin.write_text("")  # simule l'exécutable compilé
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(exe)):
            resolved, script = runner.get_main_runner()
        assert Path(resolved).name == "main.bin"
        assert Path(resolved).parent == tmp_path.resolve()
        assert script is None

    def test_get_main_runner_prefere_main_bin(self, tmp_path):
        # Si plusieurs candidats existent, main.bin est préféré.
        exe = tmp_path / "webui.bin"
        (tmp_path / "main.bin").write_text("")
        (tmp_path / "main.exe").write_text("")
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(exe)):
            resolved, _ = runner.get_main_runner()
        assert Path(resolved).name == "main.bin"

    def test_get_main_runner_introuvable(self, tmp_path):
        exe = tmp_path / "webui.bin"
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(exe)):
            with pytest.raises(FileNotFoundError):
                runner.get_main_runner()
