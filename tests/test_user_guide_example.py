"""Checks the user guide example renders through Qt 6 and reacts to destination parameters."""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtWidgets import QLabel
from pyrolyze.runtime import RenderContext, dirtyof
from pyrolyze_qt6.native_host import NativePySide6Host, create_host, reconcile_window_content

from tests.user_guide.model import GuideModel
from tests.user_guide.ui import guide_app


def _labels(host: NativePySide6Host) -> dict[str, str]:
    return {
        label.objectName(): label.text()
        for label in host.root_widget.findChildren(QLabel)
        if label.objectName().startswith("weather:")
    }


def _settle(
    host: NativePySide6Host,
    ctx: RenderContext,
    posted: list[Callable[[], None]],
    expected: dict[str, str],
) -> dict[str, str]:
    """Run posted flushes on this thread until Qt shows ``expected``; tap outputs arrive asynchronously."""
    deadline = time.monotonic() + 2.0
    while True:
        while posted:
            posted.pop(0)()
            reconcile_window_content(host, ctx.committed_ui())
        host.app.processEvents()
        labels = _labels(host)
        if labels == expected or time.monotonic() > deadline:
            return labels
        time.sleep(0.01)


def test_destination_parameter_drives_each_column_independently() -> None:
    model = GuideModel()
    host = create_host()
    ctx = RenderContext()
    posted: list[Callable[[], None]] = []
    # Grip notifies from its async thread; the demo marshals these onto the Qt thread.
    ctx.set_flush_poster(posted.append)
    try:
        ctx.mount(lambda: guide_app._pyrolyze_meta._func(ctx, dirtyof(model=False), model))
        reconcile_window_content(host, ctx.committed_ui())
        assert _labels(host) == {"weather:A": "Sydney: 22.0C", "weather:B": "Melbourne: 15.0C"}

        model.set_location("B", "Paris")
        expected = {"weather:A": "Sydney: 22.0C", "weather:B": "Paris: 9.0C"}
        assert _settle(host, ctx, posted, expected) == expected

        model.set_location("A", "Melbourne")
        expected = {"weather:A": "Melbourne: 15.0C", "weather:B": "Paris: 9.0C"}
        assert _settle(host, ctx, posted, expected) == expected
    finally:
        host.close()
        ctx.close_app_contexts()
        model.close()
