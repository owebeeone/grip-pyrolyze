"""Release checks run by Gearu against an isolated candidate checkout.

Builds the distributions, validates their metadata, runs a copy of the test
suite outside the checkout against the built wheel with published dependencies
only, and smoke-tests fresh wheel and sdist installations outside the checkout.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib

BUILD_PYTHON = "3.12"
PYTHONS = ('3.12', '3.13', '3.14', '3.15')
TEST_REQUIREMENTS = ['pytest>=7', 'pyrolyze-qt6']
SMOKE = r"""
import pyrolyze
from grip_core import Grok
from grip_pyrolyze import GRIP_DEFAULT_REGISTRY, define_grip, use_grip_child_context
grip = define_grip("ReleaseSmoke.Value", 3)
grok = Grok(GRIP_DEFAULT_REGISTRY)
child = use_grip_child_context("pane", ctx=grok.main_presentation_context)
assert grok.query(grip, child).get() == 3
grok.close()
"""
# The tests run from a copy outside the checkout, so this must find the wheel
# (with its py.typed marker).
FROM_WHEEL = r"""
import pathlib, sys
import grip_pyrolyze
location = pathlib.Path(grip_pyrolyze.__file__).resolve()
checkout = pathlib.Path(sys.argv[1]).resolve()
assert checkout not in location.parents, f"grip_pyrolyze imported from the checkout: {location}"
assert (location.parent / "py.typed").is_file(), "the wheel is missing py.typed"
"""


ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
DIST = ROOT / "build" / "release" / PROJECT["version"]


def run(command: list[str], *, cwd: Path = ROOT) -> None:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", QT_QPA_PLATFORM="offscreen")
    env.pop("PYTHONPATH", None)
    env.pop("VIRTUAL_ENV", None)
    print("Running:", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True)


def uv_run(python: str, requirements: list[str]) -> list[str]:
    """A fresh environment with published dependencies only (never sibling sources)."""
    command = ["uv", "run", "--isolated", "--no-project", "--no-sources", "--python", python]
    for links in filter(None, os.environ.get("RELEASE_CHECK_FIND_LINKS", "").split(os.pathsep)):
        command += ["--find-links", links]  # local pre-release validation only
    for requirement in requirements:
        command += ["--with", requirement]
    return command + ["python"]


def artifact(pattern: str) -> str:
    matches = sorted(DIST.glob(pattern))
    if len(matches) != 1:
        raise SystemExit(f"expected one {pattern} in {DIST}, found {matches}")
    return str(matches[0])


def main() -> None:
    shutil.rmtree(DIST, ignore_errors=True)
    run(uv_run(BUILD_PYTHON, ["build==1.6.1"]) + ["-m", "build", "--outdir", str(DIST)])
    wheel, sdist = artifact("*.whl"), artifact("*.tar.gz")
    run(uv_run(BUILD_PYTHON, ["twine==7.0.0"]) + ["-m", "twine", "check", "--strict", wheel, sdist])
    with tempfile.TemporaryDirectory() as outside:
        # A copy of tests/ outside the checkout, so nothing imports src/.
        shutil.copytree(ROOT / "tests", Path(outside) / "tests")
        for python in PYTHONS:
            tested = uv_run(python, [wheel, *TEST_REQUIREMENTS])
            run(tested + ["-c", FROM_WHEEL, str(ROOT)], cwd=Path(outside))
            run(tested + ["-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=Path(outside))
    with tempfile.TemporaryDirectory() as outside:
        for distribution in (wheel, sdist):
            run(uv_run(BUILD_PYTHON, [distribution]) + ["-I", "-c", SMOKE], cwd=Path(outside))
    print(f"{PROJECT['name']} {PROJECT['version']}: release checks passed")


if __name__ == "__main__":
    main()
