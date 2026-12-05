#@pyrolyze
"""GRIP-backed reactive hooks and context helpers for PyRolyze."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar, cast

from grip_core import Drip, Grip, GripContext, GripContextLike, GripRegistry, Grok
from pyrolyze.api import app_context_override, component, pyrolyze, pyrolyze_slotted
# Hook parameters are annotated with SlotRuntimeContext itself: under postponed
# annotations pyrolyze matches the injected parameter by that class name.
from pyrolyze.runtime import (
    AppContextKey,
    AppContextStore,
    ExternalStoreRef,
    PyrolyzeWrap,
    ResolvedPyrolyzeCall,
    SlotRuntimeContext,
)


T = TypeVar("T")


GRIP_DEFAULT_REGISTRY = GripRegistry()

define_grip = GRIP_DEFAULT_REGISTRY.add

# Building a Grok starts grip-core's shared async-loop thread and creates its
# root contexts, so the default one is built on first use, not at import.
_default_grok: Grok | None = None
_default_grok_lock = threading.Lock()


def _get_default_grok() -> Grok:
    global _default_grok
    with _default_grok_lock:
        if _default_grok is None:
            _default_grok = Grok(registry=GRIP_DEFAULT_REGISTRY)
        return _default_grok


def __getattr__(name: str) -> Any:
    # GRIP_DEFAULT_GROK is a lazily created module attribute (PEP 562).
    if name == "GRIP_DEFAULT_GROK":
        return _get_default_grok()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


@dataclass(slots=True)
class GripPyrolyzeSession:
    grok: Grok = field(default_factory=lambda: _get_default_grok())
    main_home_context: GripContext = field(
        default_factory=lambda: _get_default_grok().main_home_context,
    )
    main_presentation_context: GripContext = field(
        default_factory=lambda: _get_default_grok().main_presentation_context,
    )
    host_app: object | None = None


# Set only while install_grip_session hands its session to the store's factory call.
_pending_session = threading.local()


def _session_factory(_host_app: object | None) -> GripPyrolyzeSession:
    session = getattr(_pending_session, "value", None)
    if session is None:
        raise RuntimeError(
            "grip-pyrolyze session is not installed; call "
            "install_grip_session(store, grok) before rendering"
        )
    return cast(GripPyrolyzeSession, session)


def _missing_ambient_grip_context(_host_app: object | None) -> GripContextLike:
    raise LookupError("no authored ambient grip context is available")


GRIP_PYROLYZE_SESSION_KEY = AppContextKey(
    debug_name="grip_pyrolyze.session",
    factory=_session_factory,
    close=None,
)

GRIP_CONTEXT_KEY = AppContextKey(
    debug_name="grip_pyrolyze.context",
    factory=_missing_ambient_grip_context,
    close=None,
)


def install_grip_session(
    store: AppContextStore,
    grok: Grok | None = None,
    *,
    main_presentation_context: GripContext | None = None,
    main_home_context: GripContext | None = None,
) -> GripPyrolyzeSession:
    """Install the GRIP session that the hooks read from ``store``.

    ``grok`` defaults to ``GRIP_DEFAULT_GROK``. The session's presentation and
    home contexts default to the Grok's main ones; ``use_grip`` without an
    explicit context reads from the presentation context. Call this once per
    store, before mounting a ``RenderContext`` built on that store. The caller
    keeps ownership of the Grok and closes it.
    """
    if store.has(GRIP_PYROLYZE_SESSION_KEY):
        raise RuntimeError("a grip-pyrolyze session is already installed on this store")
    resolved_grok = grok if grok is not None else _get_default_grok()
    session = GripPyrolyzeSession(
        grok=resolved_grok,
        main_home_context=(
            main_home_context if main_home_context is not None else resolved_grok.main_home_context
        ),
        main_presentation_context=(
            main_presentation_context
            if main_presentation_context is not None
            else resolved_grok.main_presentation_context
        ),
        host_app=store.host_app,
    )
    # The store has no public setter: its own get() records the value through
    # the key's factory, which returns the session pending on this thread.
    _pending_session.value = session
    try:
        installed = store.get(GRIP_PYROLYZE_SESSION_KEY)
    finally:
        _pending_session.value = None
    return installed


def use_grip_app_context(
    *,
    ctx: GripContextLike | None = None,
    __pyrolyze_ctx: SlotRuntimeContext = cast(Any, None),
) -> GripContextLike:
    if __pyrolyze_ctx is None:
        raise RuntimeError("use_grip_app_context() requires a pyrolyze plain-call runtime context")
    if ctx is not None:
        return ctx
    return _resolve_ambient_context(__pyrolyze_ctx)


# Marked slotted so push_grip_context below, in this module, slots the call and
# pyrolyze injects the runtime context (importers already detect it by annotation).
@pyrolyze_slotted
def use_grip_child_context(
    context_name: str,
    *,
    ctx: GripContextLike | None = None,
    priority: int = 0,
    __pyrolyze_ctx: SlotRuntimeContext = cast(Any, None),
) -> GripContext:
    if ctx is not None:
        parent_ctx = ctx
    else:
        if __pyrolyze_ctx is None:
            raise RuntimeError("use_grip_child_context() requires a pyrolyze plain-call runtime context")
        parent_ctx = use_grip_app_context(__pyrolyze_ctx=__pyrolyze_ctx)
    return _get_or_create_named_child_context(parent_ctx, context_name, priority=priority)


def _get_or_create_named_child_context(
    parent_ctx: GripContextLike,
    context_name: str,
    *,
    priority: int,
) -> GripContext:
    # grip-core caches named children weakly on the parent; the caller owns the child.
    key = context_name if priority == 0 else f"{context_name}@{priority}"
    return parent_ctx.get_grip_consumer_context().get_or_create_child_context(key, priority=priority)


@dataclass(frozen=True, slots=True)
class _ForwardedKwargsCall(PyrolyzeWrap):
    """Carries push_grip_context's ``**kwargs`` to the child component call.

    The compiler does not lower ``component(func, **kwargs)``, so the kwargs ride
    on the wrapped callable and are restored when the runtime resolves the call.
    """

    forwarded_kwargs: Mapping[str, Any] = field(default_factory=dict)

    def __hash__(self) -> int:
        # Consistent with the generated __eq__; the kwargs values may be unhashable.
        return hash(self.func)

    def resolve(
        self,
        *,
        args: tuple[Any, ...],
        kwargs: Mapping[str, Any],
    ) -> ResolvedPyrolyzeCall:
        return ResolvedPyrolyzeCall(
            func=self.func,
            args=args,
            kwargs={**self.forwarded_kwargs, **kwargs},
        )


# Slotted so the wrapper is rebuilt, and the child marked dirty, only when the
# component or its forwarded kwargs compare unequal to the previous render's.
@pyrolyze_slotted
def _forward_kwargs(func: Callable[..., None], kwargs: Mapping[str, Any]) -> _ForwardedKwargsCall:
    return _ForwardedKwargsCall(func, forwarded_kwargs=dict(kwargs))


@pyrolyze
def push_grip_context(
    context_name: str,
    func: Callable[..., None],
    **kwargs: Any,
) -> None:
    next_ctx = use_grip_child_context(context_name)
    child = _forward_kwargs(func, kwargs)
    with app_context_override[GRIP_CONTEXT_KEY](next_ctx):
        component(child)


def use_grip(
    grip_key: object,
    ctx: GripContextLike | object | None = None,
    *,
    __pyrolyze_ctx: SlotRuntimeContext = cast(Any, None),
) -> ExternalStoreRef[T | None]:
    """Return a reactive external-store view for ``grip_key``."""
    if ctx is not None:
        return cast(ExternalStoreRef[T | None], _resolve_explicit_context_ref(ctx, grip_key))

    if __pyrolyze_ctx is None:
        raise RuntimeError("use_grip() requires a pyrolyze plain-call runtime context")

    resolved_ctx = _resolve_ambient_context(__pyrolyze_ctx)
    return cast(ExternalStoreRef[T | None], _ref_from_grip_context(resolved_ctx, grip_key))


def _resolve_ambient_context(__pyrolyze_ctx: SlotRuntimeContext) -> GripContextLike:
    try:
        authored = __pyrolyze_ctx.get_authored_app_context(GRIP_CONTEXT_KEY)
    except LookupError:
        authored = None

    if authored is not None:
        if not isinstance(authored, GripContextLike):
            raise TypeError("GRIP_CONTEXT_KEY must resolve to a GripContextLike value")
        return authored

    session = cast(GripPyrolyzeSession, __pyrolyze_ctx.get_app_context(GRIP_PYROLYZE_SESSION_KEY))
    return session.main_presentation_context


def _resolve_explicit_context_ref(
    ctx: GripContextLike | object,
    grip_key: object,
) -> ExternalStoreRef[Any]:
    lookup = getattr(ctx, "lookup_grip", None)
    if callable(lookup):
        payload = lookup(grip_key)
        return _coerce_lookup_payload(payload, extra_unsubscribe=_callable_attr(ctx, "unsubscribe"))

    if isinstance(ctx, GripContextLike):
        return _ref_from_grip_context(
            ctx,
            grip_key,
            extra_unsubscribe=_callable_attr(ctx, "unsubscribe"),
        )

    raise TypeError("use_grip() explicit ctx must be a GripContextLike or expose lookup_grip(grip)")


def _ref_from_grip_context(
    ctx: GripContextLike,
    grip_key: object,
    *,
    extra_unsubscribe: Callable[[], None] | None = None,
) -> ExternalStoreRef[Any]:
    consumer_ctx = ctx.get_grip_consumer_context()
    drip = ctx.get_grok().query(grip_key, consumer_ctx)
    return _ref_from_drip(drip, extra_unsubscribe=extra_unsubscribe)


def _coerce_lookup_payload(
    payload: object,
    *,
    extra_unsubscribe: Callable[[], None] | None = None,
) -> ExternalStoreRef[Any]:
    if isinstance(payload, tuple):
        if len(payload) != 2:
            raise TypeError("lookup_grip() tuple results must be (source, unsubscribe)")
        source, unsubscribe = payload
        return _coerce_lookup_payload(
            source,
            extra_unsubscribe=_chain_unsubscribe(
                _coerce_unsubscribe(unsubscribe),
                extra_unsubscribe,
            ),
        )

    if isinstance(payload, ExternalStoreRef):
        return _with_extra_unsubscribe(payload, extra_unsubscribe)

    if isinstance(payload, Drip):
        return _ref_from_drip(payload, extra_unsubscribe=extra_unsubscribe)

    ref_method = getattr(payload, "ref", None)
    if callable(ref_method):
        ref = ref_method()
        if not isinstance(ref, ExternalStoreRef):
            raise TypeError("lookup_grip().ref() must return an ExternalStoreRef")
        return _with_extra_unsubscribe(ref, extra_unsubscribe)

    if callable(getattr(payload, "subscribe", None)) and callable(getattr(payload, "get", None)):
        return _with_extra_unsubscribe(
            ExternalStoreRef(
                identity=payload,
                subscribe=cast(
                    Callable[[Callable[[], None]], Callable[[], None]],
                    payload.subscribe,
                ),
                get=cast(Callable[[], Any], payload.get),
            ),
            extra_unsubscribe,
        )

    raise TypeError("lookup_grip() must return a Drip, ExternalStoreRef, or (source, unsubscribe)")


def _ref_from_drip(
    drip: Drip[Any],
    *,
    extra_unsubscribe: Callable[[], None] | None = None,
) -> ExternalStoreRef[Any]:
    def subscribe(listener: Callable[[], None]) -> Callable[[], None]:
        initialized = False

        def on_change(_value: object | None) -> None:
            nonlocal initialized
            if not initialized:
                initialized = True
                return
            listener()

        unsubscribe = drip.subscribe_priority(on_change)
        return _chain_unsubscribe(unsubscribe, extra_unsubscribe)

    return ExternalStoreRef(
        identity=drip,
        subscribe=subscribe,
        get=drip.get,
    )


def _with_extra_unsubscribe(
    ref: ExternalStoreRef[Any],
    extra_unsubscribe: Callable[[], None] | None,
) -> ExternalStoreRef[Any]:
    if extra_unsubscribe is None:
        return ref

    def subscribe(listener: Callable[[], None]) -> Callable[[], None]:
        unsubscribe = ref.subscribe(listener)
        return _chain_unsubscribe(unsubscribe, extra_unsubscribe)

    return ExternalStoreRef(
        identity=ref.identity,
        subscribe=subscribe,
        get=ref.get,
    )


def _callable_attr(value: object, name: str) -> Callable[[], None] | None:
    candidate = getattr(value, name, None)
    if callable(candidate):
        return cast(Callable[[], None], candidate)
    return None


def _coerce_unsubscribe(value: object) -> Callable[[], None] | None:
    if value is None:
        return None
    if not callable(value):
        raise TypeError("lookup_grip() unsubscribe must be callable or None")
    return cast(Callable[[], None], value)


def _chain_unsubscribe(
    first: Callable[[], None] | None,
    second: Callable[[], None] | None,
) -> Callable[[], None]:
    def unsubscribe() -> None:
        if first is not None:
            first()
        if second is not None:
            second()

    return unsubscribe


__all__ = [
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
