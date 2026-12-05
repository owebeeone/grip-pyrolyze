"""GP-3: the package must import in a fresh interpreter without pyrolyze's pytest plugin."""

from __future__ import annotations

import subprocess
import sys


def test_fresh_interpreter_imports_grip_pyrolyze_without_importing_pyrolyze_first() -> None:
    result = subprocess.run(
        [sys.executable, "-c", "from grip_pyrolyze import use_grip; print(use_grip.__name__)"],
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "use_grip"
