"""A component owns the named child context it asks for, like React's useMemo."""

from __future__ import annotations

import gc
import weakref
from collections.abc import Callable
from typing import Any

from grip_core import Grok, GripRegistry
from pyrolyze.api import pyrolyze
from pyrolyze.compiler import load_transformed_namespace
from pyrolyze.runtime import RenderContext, dirtyof


def test_component_keeps_named_child_alive_while_mounted_and_releases_it_after() -> None:
    grok = Grok(GripRegistry())
    parent = grok.main_presentation_context
    child_refs: list[weakref.ref[Any]] = []
    setters: dict[str, Callable[[bool], None]] = {}

    def remember(child: object) -> None:
        child_refs.append(weakref.ref(child))

    namespace = load_transformed_namespace(
        """
from pyrolyze.api import pyrolyze, use_state
from grip_pyrolyze import use_grip_child_context

@pyrolyze
def pane(parent):
    child = use_grip_child_context("pane", ctx=parent)
    remember(child)

@pyrolyze
def app(parent):
    show, set_show = use_state(True)
    SETTERS["show"] = set_show
    if show:
        pane(parent)
""",
        module_name="tests.child_context_lifetime",
        globals_dict={"pyrolyze": pyrolyze, "remember": remember, "SETTERS": setters},
    )
    ctx = RenderContext()
    render = namespace["app"]._pyrolyze_meta._func
    try:
        ctx.mount(lambda: render(ctx, dirtyof(), parent))
        gc.collect()
        assert child_refs and child_refs[-1]() is not None
        assert parent.get_or_create_child_context("pane") is child_refs[-1]()

        setters["show"](False)
        ctx.run_pending_invalidations()
        gc.collect()
        assert child_refs[-1]() is None
    finally:
        ctx.close_app_contexts()
        grok.close()
