"""GP-1 / GP-2: the ambient-context hooks work in real renders, without an explicit ctx.

Each test compiles a small ``@pyrolyze`` module, installs the GRIP session the way
``grip-py-demo`` does (``src/grip_pyrolyze_demo/main.py``), and mounts it in a
real ``RenderContext`` so pyrolyze itself injects the runtime context.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from textwrap import dedent
from typing import Any

import pytest
from grip_core import Grip, GripContext, GripRegistry, Grok, create_atom_value_tap
from pyrolyze.compiler import load_transformed_namespace
from pyrolyze.runtime import AppContextStore, RenderContext, dirtyof

from grip_pyrolyze import GRIP_PYROLYZE_SESSION_KEY, GripPyrolyzeSession


@dataclass(slots=True)
class GripSetup:
    grok: Grok
    grip: Grip[str]
    main_context: GripContext
    pane_context: GripContext


@pytest.fixture
def grip_setup() -> Iterator[GripSetup]:
    registry = GripRegistry()
    grip = registry.add("RrL18.Value", "default")
    grok = Grok(registry=registry)
    main_context = grok.main_presentation_context
    main_context.register_tap(create_atom_value_tap(grip, initial="main"))
    # The child that use_grip_child_context("pane") resolves under the main context.
    pane_context = main_context.get_or_create_child_context("pane")
    pane_context.register_tap(create_atom_value_tap(grip, initial="pane"))
    try:
        yield GripSetup(grok=grok, grip=grip, main_context=main_context, pane_context=pane_context)
    finally:
        grok.close()


def _render(setup: GripSetup, source: str, component: str, **globals_: Any) -> None:
    namespace = load_transformed_namespace(
        dedent(source),
        module_name=f"tests._rr_l18_{component}",
        globals_dict={"G": setup.grip, **globals_},
    )
    root = namespace[component]

    store = AppContextStore(host_app=None)
    # Mirrors grip-py-demo's session install until a public installer exists (GP-4).
    store._values[GRIP_PYROLYZE_SESSION_KEY] = GripPyrolyzeSession(
        grok=setup.grok,
        main_home_context=setup.grok.main_home_context,
        main_presentation_context=setup.main_context,
    )
    store._creation_order.append(GRIP_PYROLYZE_SESSION_KEY)
    ctx = RenderContext(app_context_store=store)
    try:
        ctx.mount(lambda: root._pyrolyze_meta._func(ctx, dirtyof()))  # type: ignore[attr-defined]
    finally:
        ctx.close_app_contexts()


def test_use_grip_without_ctx_reads_the_session_presentation_context(grip_setup: GripSetup) -> None:
    seen: list[object] = []
    _render(
        grip_setup,
        """
        from grip_pyrolyze import use_grip
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def leaf() -> None:
            value = use_grip(G)
            seen.append(value)
        """,
        "leaf",
        seen=seen,
    )

    assert seen == ["main"]


def test_use_grip_app_context_returns_the_session_presentation_context(grip_setup: GripSetup) -> None:
    seen: list[object] = []
    _render(
        grip_setup,
        """
        from grip_pyrolyze import use_grip_app_context
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def helpers() -> None:
            ambient = use_grip_app_context()
            seen.append(ambient)
        """,
        "helpers",
        seen=seen,
    )

    assert seen == [grip_setup.main_context]


def test_use_grip_child_context_resolves_a_named_child_of_the_ambient_context(grip_setup: GripSetup) -> None:
    seen: list[object] = []
    _render(
        grip_setup,
        """
        from grip_pyrolyze import use_grip_child_context
        from pyrolyze.api import pyrolyze

        @pyrolyze
        def helpers() -> None:
            child = use_grip_child_context("pane")
            seen.append(child)
        """,
        "helpers",
        seen=seen,
    )

    assert seen == [grip_setup.pane_context]


@pytest.mark.xfail(strict=True, reason="GP-2: push_grip_context passes a None runtime context")
def test_push_grip_context_renders_the_child_under_the_named_child_context(grip_setup: GripSetup) -> None:
    seen: list[tuple[str, object]] = []
    _render(
        grip_setup,
        """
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
        """,
        "pushed",
        seen=seen,
    )

    assert seen == [("outside", "main"), ("inside", "pane")]
