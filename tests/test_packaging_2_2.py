"""Contrato de versión y empaquetado de CADe-Linx 2.2 beta."""
import shutil
import subprocess
from pathlib import Path

import pytest

from app_version import __version__


ROOT = Path(__file__).resolve().parents[1]


def test_declared_version_and_interface_are_2_2_beta():
    assert __version__ == "2.2.0-beta.1"
    ui = (ROOT / "ui/main_window.py").read_text(encoding="utf-8")
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert 'QLabel(f"v{__version__}")' in ui
    assert "app.setApplicationVersion(__version__)" in main


def test_build_workflow_is_safe_for_experimental_branch():
    workflow = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
    assert '"develop/simulator-refactor"' in workflow
    assert 'TAG="v2.2.0-beta.1"' in workflow
    assert 'grep -qiE --' in workflow
    assert "startsWith(github.ref, 'refs/tags/v')" in workflow
    assert "needs.build-macos.result == 'success'" in workflow
    assert 'PKG_NAME="cade-linx-beta"' in workflow


def test_debian_beta_installs_separately_and_includes_version():
    script = (ROOT / "build_deb.sh").read_text(encoding="utf-8")
    assert 'PKG_NAME="cade-linx-beta"' in script
    assert 'BIN_NAME="cade-linx-beta"' in script
    assert 'REGISTER_MIME=0' in script
    assert "cp main.py app_version.py" in script
    assert 'MODE="${2:-beta}"' in script
    if shutil.which("bash") is None:
        pytest.skip("Bash no está disponible en este sistema")
    subprocess.run(["bash", "-n", str(ROOT / "build_deb.sh")], check=True)
