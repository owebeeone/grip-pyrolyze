"""GRIP integration and helpers for PyRolyze."""

# Installs pyrolyze's import hook so the #@pyrolyze-marked core module is transformed.
import pyrolyze  # noqa: F401  # isort: skip

from typing import Any

from . import core as _core
from .buffered_text import BufferedTextInput
from .core import (
    GRIP_CONTEXT_KEY,
    GRIP_DEFAULT_REGISTRY,
    GRIP_PYROLYZE_SESSION_KEY,
    GripPyrolyzeSession,
    define_grip,
    install_grip_session,
    push_grip_context,
    use_grip,
    use_grip_app_context,
    use_grip_child_context,
)


def __getattr__(name: str) -> Any:
    # GRIP_DEFAULT_GROK is created on first access, not at import (see core).
    if name == "GRIP_DEFAULT_GROK":
        return _core.GRIP_DEFAULT_GROK
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "BufferedTextInput",
    "GRIP_CONTEXT_KEY",
    "GRIP_DEFAULT_GROK",
    "GRIP_DEFAULT_REGISTRY",
    "GRIP_PYROLYZE_SESSION_KEY",
    "GripPyrolyzeSession",
    "define_grip",
    "install_grip_session",
    "push_grip_context",
    "use_grip",
    "use_grip_app_context",
    "use_grip_child_context",
]
