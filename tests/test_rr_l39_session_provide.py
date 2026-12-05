"""GP-4: install_grip_session supplies the session through AppContextStore.provide."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from grip_core import GripRegistry, Grok
from pyrolyze.runtime import AppContextKey, AppContextStore


class _RecordingStore(AppContextStore):
    def __init__(self) -> None:
        super().__init__(host_app=None)
        self.provided: list[tuple[AppContextKey[Any], object]] = []

    def provide(self, key: AppContextKey[Any], value: Any) -> Any:
        self.provided.append((key, value))
        return super().provide(key, value)


@pytest.fixture
def grok() -> Iterator[Grok]:
    grok = Grok(registry=GripRegistry())
    yield grok
    grok.close()


def test_install_grip_session_provides_the_session_to_the_store(grok: Grok) -> None:
    from grip_pyrolyze import GRIP_PYROLYZE_SESSION_KEY, install_grip_session

    store = _RecordingStore()

    session = install_grip_session(store, grok)

    assert store.provided == [(GRIP_PYROLYZE_SESSION_KEY, session)]
    assert store.get(GRIP_PYROLYZE_SESSION_KEY) is session


def test_install_grip_session_on_a_closed_store_raises(grok: Grok) -> None:
    from grip_pyrolyze import install_grip_session

    store = AppContextStore(host_app=None)
    store.close_all()

    with pytest.raises(RuntimeError, match="closed"):
        install_grip_session(store, grok)
