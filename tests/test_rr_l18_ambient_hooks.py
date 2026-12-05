"""GP-1 / GP-2: the ambient-context hooks work in real renders, without an explicit ctx.

Each test compiles a small ``@pyrolyze`` module, installs the GRIP session with
``install_grip_session``, and mounts it in a
real ``RenderContext`` so pyrolyze itself injects the runtime context.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from textwrap import dedent
from typing import Any

import pytest
from grip_core import AtomValueTap, Grip, GripContext, GripRegistry, Grok, create_atom_value_tap
from pyrolyze.compiler import load_transformed_namespace
from pyrolyze.runtime import AppContextStore, RenderContext, dirtyof

from grip_pyrolyze import install_grip_session


@dataclass(slots=True)
class GripSetup:
    grok: Grok
    grip: Grip[str]
    main_context: GripContext
    pane_context: GripContext
    pane_tap: AtomValueTap


@pytest.fixture
def grip_setup() -> Iterator[GripSetup]:
    registry = GripRegistry()
    grip = registry.add("RrL18.Value", "default")
    grok = Grok(registry=registry)
    main_context = grok.main_presentation_context
    main_context.register_tap(create_atom_value_tap(grip, initial="main"))
    # The child that use_grip_child_context("pane") resolves under the main context.
    pane_context = main_context.get_or_create_child_context("pane")
    pane_tap = create_atom_value_tap(grip, initial="pane")
    pane_context.register_tap(pane_tap)
    try:
        yield GripSetup(
            grok=grok,
            grip=grip,
            main_context=main_context,
            pane_context=pane_context,
            pane_tap=pane_tap,
        )
    finally:
        grok.close()


@contextmanager
def _mounted(setup: GripSetup, source: str, component: str, **globals_: Any) -> Iterator[RenderContext]:
    namespace = load_transformed_namespace(
        dedent(source),
        module_name=f"tests._rr_l18_{component}",
        globals_dict={"G": setup.grip, **globals_},
    )
    root = namespace[component]

    store = AppContextStore(host_app=None)
    install_grip_session(store, setup.grok, main_presentation_context=setup.main_context)
    ctx = RenderContext(app_context_store=store)
    try:
        ctx.mount(lambda: root._pyrolyze_meta._func(ctx, dirtyof()))  # type: ignore[attr-defined]
        yield ctx
    finally:
        ctx.close_app_contexts()


def test_use_grip_without_ctx_reads_the_session_presentation_context(grip_setup: GripSetup) -> None:
    seen: list[object] = []
    source = """
        from grip_pyrolyze import use_grip
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def leaf() -> None:
            value = use_grip(G)
            seen.append(value)
        """
    with _mounted(grip_setup, source, "leaf", seen=seen):
        pass

    assert seen == ["main"]


def test_use_grip_app_context_returns_the_session_presentation_context(grip_setup: GripSetup) -> None:
    seen: list[object] = []
    source = """
        from grip_pyrolyze import use_grip_app_context
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def helpers() -> None:
            ambient = use_grip_app_context()
            seen.append(ambient)
        """
    with _mounted(grip_setup, source, "helpers", seen=seen):
        pass

    assert seen == [grip_setup.main_context]


def test_use_grip_child_context_resolves_a_named_child_of_the_ambient_context(grip_setup: GripSetup) -> None:
    seen: list[object] = []
    source = """
        from grip_pyrolyze import use_grip_child_context
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def helpers() -> None:
            child = use_grip_child_context("pane")
            seen.append(child)
        """
    with _mounted(grip_setup, source, "helpers", seen=seen):
        pass

    assert seen == [grip_setup.pane_context]


def test_push_grip_context_renders_the_child_under_the_named_child_context(grip_setup: GripSetup) -> None:
    seen: list[tuple[str, object]] = []
    source = """
        from grip_pyrolyze import push_grip_context, use_grip
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def leaf(label: str) -> None:
            value = use_grip(G)
            seen.append((label, value))

        @pyrolyze
        def pushed() -> None:
            leaf("outside")
            push_grip_context("pane", leaf, label="inside")
        """
    with _mounted(grip_setup, source, "pushed", seen=seen):
        pass

    assert seen == [("outside", "main"), ("inside", "pane")]


def test_push_grip_context_rerenders_the_child_when_a_forwarded_kwarg_changes(grip_setup: GripSetup) -> None:
    seen: list[tuple[str, object]] = []
    setters: list[Callable[[str], None]] = []
    tokens: list[object] = []
    source = """
        from grip_pyrolyze import push_grip_context, use_grip
        from pyrolyze.api import pyrolyze, use_state

        @pyrolyze
        def leaf(label: str) -> None:
            value = use_grip(G)
            mount_token, _set_token = use_state(object())
            seen.append((label, value))
            tokens.append(mount_token)

        @pyrolyze
        def pushed() -> None:
            label, set_label = use_state("first")
            setters.append(set_label)
            push_grip_context("pane", leaf, label=label)
        """
    with _mounted(grip_setup, source, "pushed", seen=seen, setters=setters, tokens=tokens) as ctx:
        assert seen == [("first", "pane")]

        setters[-1]("second")
        ctx.run_pending_invalidations()

    assert seen == [("first", "pane"), ("second", "pane")]
    # Re-rendered in place, not remounted: the child's local state survives.
    assert len(tokens) == 2 and tokens[0] is tokens[1]


def test_push_grip_context_skips_the_child_when_forwarded_kwargs_are_unchanged(grip_setup: GripSetup) -> None:
    seen: list[str] = []
    setters: list[Callable[[int], None]] = []
    source = """
        from grip_pyrolyze import push_grip_context
        from pyrolyze.api import pyrolyze, use_state

        @pyrolyze
        def leaf(label: str) -> None:
            seen.append(label)

        @pyrolyze
        def pushed() -> None:
            unrelated, set_unrelated = use_state(0)
            setters.append(set_unrelated)
            push_grip_context("pane", leaf, label="same")
        """
    with _mounted(grip_setup, source, "pushed", seen=seen, setters=setters) as ctx:
        setters[-1](1)
        ctx.run_pending_invalidations()
        assert len(setters) == 2

    assert seen == ["same"]


def test_push_grip_context_child_reacts_to_its_child_context_grip(grip_setup: GripSetup) -> None:
    seen: list[object] = []
    source = """
        from grip_pyrolyze import push_grip_context, use_grip
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def leaf() -> None:
            value = use_grip(G)
            seen.append(value)

        @pyrolyze
        def pushed() -> None:
            push_grip_context("pane", leaf)
        """
    with _mounted(grip_setup, source, "pushed", seen=seen) as ctx:
        posted: list[Callable[[], None]] = []
        # Grip notifies from its async thread; run the posted flushes here.
        ctx.set_flush_poster(posted.append)
        assert seen == ["pane"]

        grip_setup.pane_tap.set("pane-updated")
        deadline = time.monotonic() + 2.0
        while seen[-1] != "pane-updated" and time.monotonic() < deadline:
            while posted:
                posted.pop(0)()
            time.sleep(0.01)

    assert seen == ["pane", "pane-updated"]
