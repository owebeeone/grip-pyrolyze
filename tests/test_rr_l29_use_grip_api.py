"""GP-5: use_grip's typed signature, no duck-typed lookup protocol, and composition."""

from __future__ import annotations

import time
import typing
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from textwrap import dedent
from typing import Any

import pytest
from grip_core import AtomValueTap, Grip, GripRegistry, Grok, create_atom_value_tap
from pyrolyze.compiler import load_transformed_namespace
from pyrolyze.runtime import AppContextStore, ExternalStoreRef, RenderContext, dirtyof

from grip_pyrolyze import install_grip_session, use_grip


def test_use_grip_is_typed_by_the_grip_value_type() -> None:
    hints = typing.get_type_hints(use_grip)
    (type_var,) = typing.get_args(hints["grip"])

    assert typing.get_origin(hints["grip"]) is Grip
    assert isinstance(type_var, typing.TypeVar)
    assert hints["return"] == ExternalStoreRef[type_var | None]


def test_use_grip_rejects_a_context_that_only_exposes_lookup_grip() -> None:
    class LookupOnly:
        def lookup_grip(self, grip: object) -> object:
            raise AssertionError("the lookup_grip protocol is not supported")

    with pytest.raises(TypeError, match="GripContextLike"):
        use_grip(GripRegistry().add("RrL29.Lookup", 0), LookupOnly(), __pyrolyze_ctx=object())  # type: ignore[arg-type]


def test_grip_pyrolyze_core_no_longer_has_the_lookup_protocol_helpers() -> None:
    from grip_pyrolyze import core

    assert not hasattr(core, "_coerce_lookup_payload")
    assert not hasattr(core, "_resolve_explicit_context_ref")


class _Setup:
    def __init__(self) -> None:
        registry = GripRegistry()
        self.first: Grip[str] = registry.add("RrL29.First", "first-default")
        self.second: Grip[str] = registry.add("RrL29.Second", "second-default")
        self.grok = Grok(registry=registry)
        context = self.grok.main_presentation_context
        self.first_tap: AtomValueTap = create_atom_value_tap(self.first, initial="a")
        self.second_tap: AtomValueTap = create_atom_value_tap(self.second, initial="b")
        context.register_tap(self.first_tap)
        context.register_tap(self.second_tap)


@pytest.fixture
def setup() -> Iterator[_Setup]:
    value = _Setup()
    try:
        yield value
    finally:
        value.grok.close()


@contextmanager
def _mounted(setup: _Setup, source: str, component: str, **globals_: Any) -> Iterator[tuple[RenderContext, Callable[[], None]]]:
    namespace = load_transformed_namespace(
        dedent(source),
        module_name=f"tests._rr_l29_{component}",
        globals_dict={"A": setup.first, "B": setup.second, **globals_},
    )
    root = namespace[component]
    store = AppContextStore(host_app=None)
    install_grip_session(store, setup.grok)
    ctx = RenderContext(app_context_store=store)
    posted: list[Callable[[], None]] = []
    # Grip notifies from its async thread; flushes are run here instead.
    ctx.set_flush_poster(posted.append)

    def pump() -> None:
        while posted:
            posted.pop(0)()

    try:
        ctx.mount(lambda: root._pyrolyze_meta._func(ctx, dirtyof()))  # type: ignore[attr-defined]
        yield ctx, pump
    finally:
        ctx.close_app_contexts()


def _wait_for(pump: Callable[[], None], done: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 2.0
    while not done() and time.monotonic() < deadline:
        pump()
        time.sleep(0.01)


def test_two_use_grip_calls_in_one_component_track_their_own_grips(setup: _Setup) -> None:
    seen: list[tuple[object, object, object]] = []
    source = """
        from grip_pyrolyze import use_grip
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def pair() -> None:
            first = use_grip(A)
            second = use_grip(B)
            again = use_grip(A)
            seen.append((first, second, again))
        """
    with _mounted(setup, source, "pair", seen=seen) as (_ctx, pump):
        assert seen == [("a", "b", "a")]

        setup.second_tap.set("b2")
        _wait_for(pump, lambda: seen[-1][1] == "b2")
        setup.first_tap.set("a2")
        _wait_for(pump, lambda: seen[-1][0] == "a2")

    assert seen[-1] == ("a2", "b2", "a2")


def test_a_custom_helper_forwarding_the_runtime_context_composes(setup: _Setup) -> None:
    seen: list[tuple[object, object]] = []
    source = """
        from typing import Any, cast

        from grip_pyrolyze import use_grip
        from pyrolyze.api import pyrolyze, pyrolyze_slotted
        from pyrolyze.runtime import SlotRuntimeContext

        @pyrolyze_slotted
        def use_value(grip, *, __pyrolyze_ctx: SlotRuntimeContext = cast(Any, None)):
            return use_grip(grip, __pyrolyze_ctx=__pyrolyze_ctx)

        @pyrolyze
        def pair() -> None:
            first = use_value(A)
            second = use_value(B)
            seen.append((first, second))
        """
    with _mounted(setup, source, "pair", seen=seen) as (_ctx, pump):
        assert seen == [("a", "b")]

        setup.second_tap.set("b2")
        _wait_for(pump, lambda: seen[-1] == ("a", "b2"))
        setup.first_tap.set("a2")
        _wait_for(pump, lambda: seen[-1] == ("a2", "b2"))

    assert seen[-1] == ("a2", "b2")
