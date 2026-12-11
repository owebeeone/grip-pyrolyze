"""Run the same Grip-themed composite through each native host."""

import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize("backend", ["qt", "tk"])
@pytest.mark.parametrize("mode", ["transactional", "direct"])
def test_themed_panel_native_host(backend: str, mode: str) -> None:
    pytest.importorskip({"qt": "pyrolyze_qt6", "tk": "pyrolyze_tk"}[backend])
    root = Path(__file__).resolve().parents[1]
    if not (root / "examples" / "themed_panel").is_dir():
        pytest.skip("the demo sources are only included in the repository")
    result = subprocess.run(
        [sys.executable, "-m", "examples.themed_panel", backend, "--check"],
        cwd=root,
        env={**os.environ, "PYROLYZE_RUNTIME_MODE": mode},
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr or result.stdout
