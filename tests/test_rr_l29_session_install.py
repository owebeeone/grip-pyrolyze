"""GP-4: the GRIP session is installed through public API, and importing has no side effects."""

from __future__ import annotations

import subprocess
import sys
import textwrap

import pytest
from grip_core import GripRegistry, Grok
from pyrolyze.runtime import AppContextStore


def _run_fresh(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_importing_grip_pyrolyze_starts_no_thread_and_creates_no_grok() -> None:
    result = _run_fresh(
        """
        import gc
        import threading

        import grip_pyrolyze
        from grip_core import GrokImpl

        threads = sorted(t.name for t in threading.enumerate() if t is not threading.main_thread())
        groks = sum(isinstance(item, GrokImpl) for item in gc.get_objects())
        print(threads, groks)
        """
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[] 0"


def test_default_grok_is_created_once_on_first_access() -> None:
    result = _run_fresh(
        """
        import grip_pyrolyze
        from grip_pyrolyze import core

        first = grip_pyrolyze.GRIP_DEFAULT_GROK
        print(first is core.GRIP_DEFAULT_GROK, first.get_registry() is grip_pyrolyze.GRIP_DEFAULT_REGISTRY)
        first.close()
        """
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True True"


@pytest.fixture
def grok() -> Grok:
    grok = Grok(registry=GripRegistry())
    yield grok
    grok.close()


def test_install_grip_session_makes_the_session_available_from_the_store(grok: Grok) -> None:
    from grip_pyrolyze import GRIP_PYROLYZE_SESSION_KEY, GripPyrolyzeSession, install_grip_session

    host_app = object()
    store = AppContextStore(host_app=host_app)

    session = install_grip_session(store, grok)

    assert isinstance(session, GripPyrolyzeSession)
    assert store.get(GRIP_PYROLYZE_SESSION_KEY) is session
    assert session.grok is grok
    assert session.main_home_context is grok.main_home_context
    assert session.main_presentation_context is grok.main_presentation_context
    assert session.host_app is host_app


def test_install_grip_session_accepts_an_explicit_presentation_context(grok: Grok) -> None:
    from grip_pyrolyze import GRIP_PYROLYZE_SESSION_KEY, install_grip_session

    store = AppContextStore(host_app=None)
    pane = grok.main_presentation_context.get_or_create_child_context("pane")

    install_grip_session(store, grok, main_presentation_context=pane)

    assert store.get(GRIP_PYROLYZE_SESSION_KEY).main_presentation_context is pane


def test_install_grip_session_twice_on_one_store_raises(grok: Grok) -> None:
    from grip_pyrolyze import install_grip_session

    store = AppContextStore(host_app=None)
    install_grip_session(store, grok)

    with pytest.raises(RuntimeError, match="already installed"):
        install_grip_session(store, grok)


def test_reading_the_session_without_installing_it_names_the_installer() -> None:
    from grip_pyrolyze import GRIP_PYROLYZE_SESSION_KEY

    store = AppContextStore(host_app=None)

    with pytest.raises(RuntimeError, match="install_grip_session"):
        store.get(GRIP_PYROLYZE_SESSION_KEY)


def test_only_one_name_is_exported_for_the_ambient_context_key() -> None:
    import grip_pyrolyze
    from grip_pyrolyze import core

    assert "GRIP_CONTEXT_KEY" in grip_pyrolyze.__all__
    assert not hasattr(grip_pyrolyze, "GRIP_LOCAL_CONTEXT")
    assert not hasattr(core, "GRIP_LOCAL_CONTEXT")
