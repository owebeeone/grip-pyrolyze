# Grip + PyRolyze User Guide

Building user interfaces with `grip-core-py` (state graph, imported as `grip_core`), `grip-pyrolyze` (bridge)
and `pyrolyze` (reactive UI).

The reference application is the Grip PyRolyze Demo in the `grip-py-demo`
repository, package `src/grip_pyrolyze_demo/`. Run it from that repository's
root with `uv run --python 3.12 --locked grip-pyrolyze-demo`. A minimal Qt 6
example lives in this repository: `tests/user_guide/` and
`tests/test_user_guide_example.py`.

| Demo file | Pattern |
| --- | --- |
| `grips.py` | Grip definitions |
| `demo_runtime.py` | Model: owns the `Grok`, taps, contexts and intent methods |
| `taps.py` | `ClockTap` (pushed), `CalculatorTap` (action grips), `FormulaWeatherTap` (destination parameter) |
| `description.py` | Function tap with home parameters |
| `openmeteo_taps.py` | Async taps chained through destination parameters |
| `coin_scopes.py` | Per-pane matching contexts |
| `ui.py` | `@pyrolyze` components |
| `main.py` | Host wiring |
| `editors.py` | Native edit-signal wiring |
| `tests/conftest.py`, `tests/test_pyrolyze_demo_*.py` | Headless Qt tests, network stubs |

## Model

- All application state lives in the Grip graph. Taps produce grip values;
  contexts determine which tap a consumer sees.
- Components only read (`use_grip(grip, ctx)`) and render. They re-render when
  a grip they read changes.
- Events call model intent methods that write to input taps. Data flows one
  way: event -> input tap -> graph -> component.
- The same grip read in different contexts can have different values.

| Term | Surface |
| --- | --- |
| Grip | `define_grip(name, default)`, `define_grip(name, value_type=T)` (nullable) |
| Tap | `create_atom_value_tap`, `MultiAtomValueTap`, `create_function_tap`, `create_async_tap`, `BaseTap` subclass |
| Drip | `grok.query(grip, ctx)`; `.get()` |
| Grok | `Grok(GRIP_DEFAULT_REGISTRY)` |
| Home context | where a tap is registered: `ctx.register_tap(tap)` |
| Destination context | where a grip is queried: the `ctx` in `use_grip` |
| Destination parameter | tap input read from each destination's lineage |
| Home parameter | tap input read from the tap's home lineage |
| Matching context | pane with `home` (inputs) and `presentation` (outputs); selects taps by query |

## Context graph

`Grok` creates `main_home_context` and its child `main_presentation_context`.
Register shared taps at `main_home_context`; create pane contexts under
`main_presentation_context`. A query resolves to the nearest providing tap in
the context's lineage, so a tap on a child shadows one above it.

Demo layout:

```text
main_home_context            ClockTap, CalculatorTap, count/tab/page-size atoms,
  |                          LocationToGeoTap, weather-provider atom
  +-- main_presentation_context (runtime.main_context)
        |                    TapMatcher: meteo | mock weather tap
        +-- "description"    DESCRIPTION atom + function tap (slug, stats)
        +-- "header"         LOCATION atom = "Sydney"
        +-- "weather:A"      LOCATION atom = "Sydney"
        +-- "weather:B"      LOCATION atom = "Melbourne"
        +-- coins:<visit>:A|B  matching contexts (Coins tab only)
```

- Create pane contexts once, in the model, by name:
  `use_grip_child_context("weather:A", ctx=main)` or
  `main.get_or_create_child_context("weather:A", init=...)`. Both use the
  parent's weak cache and return the same child for the same name.
- The cache does not keep a child alive. Its owner does: the model that stores
  it, or the component that asked for it (until it unmounts). A child that is
  only queried stays alive through its drips; a child that only provides taps
  must be held by its owner, or it and its taps are released.
- Never create taps inside a component body.
- Keep contexts on the model and pass them to components.

## Destination parameters

Use them when one tap serves several panes and each pane supplies its own
input (demo weather columns; `tests/user_guide/model.py`):

1. Register one tap at the home context with
   `destination_param_grips=[LOCATION]`.
2. Register a `LOCATION` input tap in each pane context.
3. Query the output at the pane context: `use_grip(TEMP_C, pane_ctx)`.

The tap reads `LOCATION` from each destination and publishes per destination;
changing pane B's location recomputes pane B only.

```python
temperature_tap = create_function_tap(
    provides=[GuideGrips.TEMP_C],
    destination_param_grips=[GuideGrips.LOCATION],
    compute=lambda args: {
        GuideGrips.TEMP_C: TEMPERATURES.get(args.get_destination_param(GuideGrips.LOCATION)),
    },
)
grok.main_home_context.register_tap(temperature_tap)
```

A `BaseTap` subclass must handle `produce()` for one destination and for all
destinations (`FormulaWeatherTap`):

```python
def produce(self, *, dest_context: GripContext | None = None) -> None:
    if dest_context is not None:
        self.publish(self._updates_for_context(dest_context), dest_context=dest_context)
        return
    if self._producer is None:
        return
    for node in tuple(self._producer.get_destinations().keys()):
        context = node.get_context()
        if context is not None:
            self.publish(self._updates_for_context(context), dest_context=context)

def _updates_for_context(self, context: GripContext) -> dict[Grip[Any], Any]:
    location = self.get_destination_param_value(context, self._grips.WEATHER_LOCATION)
    ...
```

- **Chaining:** `LocationToGeoTap` reads `LOCATION` and provides `GEO_LAT`,
  `GEO_LNG` and `GEO_LABEL`; `OpenMeteoWeatherTap` reads `GEO_LAT` and
  `GEO_LNG`. The whole chain resolves per pane.
- **Another region:** the header gets Sydney's temperature from the same tap by
  giving the `"header"` context its own `LOCATION` atom.

| Input | Declare as | A change recomputes |
| --- | --- | --- |
| Per pane (location, product) | `destination_param_grips` | affected destinations only |
| Tap-wide (mode, config, source text in the tap's scope) | `home_param_grips` | all destinations of the tap |

Home parameter example: `description.py` registers the function tap next to the
`DESCRIPTION` atom and reads it with `get_home_param_value(...)`.

**Timing:** taps receive parameter changes asynchronously, on Grip's async
thread. After `location_tap.set("Paris")` the input updates immediately and the
derived output arrives shortly after, from another thread. Render outputs as
possibly pending (`'-'` for `None`), marshal flushes to the UI thread, and wait
for outputs in tests.

## Taps

| Need | Tap | Demo |
| --- | --- | --- |
| Settable value | `create_atom_value_tap(GRIP, initial=...)` | count, tab, locations |
| Related values or actions as grips | `MultiAtomValueTap({grip: value})` | `CalculatorTap` publishes callables |
| Synchronously derived value | `create_function_tap(...)` | `description.py` |
| Externally pushed value | `BaseTap`; call `self.produce()` on change | `ClockTap` |
| Per-destination value | function tap or `BaseTap` with `destination_param_grips` | `FormulaWeatherTap` |
| Async fetch | `create_async_tap(..., fetcher=...)`; the demo hand-rolls a worker thread instead | `OpenMeteoWeatherTap` |
| Runtime choice of implementation | matcher / matching context | below |

Grips: define each once at import time as a class constant
(`PAGE_SIZE: Grip[int] = define_grip("PageSize", 50)`), with namespaced names
(`"Weather.TempC"`). A duplicate name raises `DuplicateGrip`. Action grips use
`value_type=object` and hold callables that the model invokes.

## Provider selection

Global switch (weather provider): `TapMatcher(grok.main_home_context, main_context)`
plus one `QueryBinding(id=..., query=with_one_of(PROVIDER, "meteo").build(), tap=..., base_score=5)`
per implementation. Setting the `PROVIDER` atom switches the tap serving
consumers under `main_context`.

Per pane (`coin_scopes.py`):

```python
context = parent.get_or_create_matching_context(f"coins:{visit}:{column}")
home = context.get_grip_home_context()          # inputs here
home.register_tap(create_atom_value_tap(COIN_SOURCE, initial="mock"))
context.add_binding(QueryBinding(
    id="coin-mock", query=with_one_of(COIN_SOURCE, "mock").build(),
    tap=MockCoinTapFactory(grips), base_score=5,
))
# outputs: use_grip(COIN_PRICE_USD, context)
```

Release a removed pane (`remove_binding`, `unregister_tap`) only after the render
that unmounts it has been committed; the demo calls
`runtime.release_unmounted_scopes()` from its reconcile step.

## Components

- `#@pyrolyze` on line 1 or 2 of the module; `@pyrolyze` on each component.
- The compiler import hook must be installed before your own `#@pyrolyze`
  modules are imported. Importing `pyrolyze`, any `pyrolyze.*` module or
  `grip_pyrolyze` installs it, so import one of them first, for example in the
  package `__init__.py` (demo `__init__.py`). `grip_pyrolyze` itself can be
  imported first in a fresh interpreter. Pytest's plugin handles tests.
- `from grip_pyrolyze import use_grip`. Inside a component,
  `value = use_grip(GRIP, ctx)` evaluates to the current value and subscribes.
  The call must be the right-hand side of an assignment in the component body:
  in any other position (an argument, an f-string, a condition) the compiler
  does not slot it, so the component never subscribes: with a `ctx` you get a
  raw `ExternalStoreRef` instead of the value, and without one the call raises
  `RuntimeError: use_grip() requires a pyrolyze plain-call runtime context`.
  The `use_grip` in `pyrolyze.api` is a lower-level hook taking an external
  store.
- Pass the context explicitly, as the demo does throughout, or rely on the
  ambient context (below).
- Components format values only; no state computation, no `tap.set(...)`
  during render.
- Loops use `keyed(items, key=...)` with stable keys. Conditionals are plain
  `if`; switching branches mounts and unmounts subtrees.

Qt widgets:

- `from pyrolyze_qt6.generated_library import PySide6UiLibrary as Qt`.
- `Qt.CQ<QtClass>(...)` (for example `CQLabel`, `CQPushButton`, `CQComboBox`);
  containers use `with Qt.CQVBoxLayout(): ...`.
- Props are Qt property names (`objectName`, `enabled`, `currentText`); signals
  are `on_<signal>` (`on_clicked`, `on_currentTextChanged`). An unknown prop
  raises `ValueError`.
- Give interactive widgets stable `objectName`s.
- Handlers call intent methods:
  `on_clicked=partial(runtime.set_tab, tab)`.

Editable text: pass `text=MISSING` while the user is editing (a `MISSING` prop
is skipped, so the widget keeps its value), otherwise the model value. Wire
user edits through `textEdited` and `editingFinished`, not `textChanged`,
which also fires on programmatic writes (`editors.py`).

Ambient context (unused by the demo): without `ctx`, `use_grip` reads from the
context pushed for the subtree through `GRIP_CONTEXT_KEY`, else from the
installed session's `main_presentation_context`. If no session was installed
on the store it raises `RuntimeError` naming `install_grip_session`.

- `push_grip_context("pane", leaf, label="A")` renders the `@pyrolyze`
  component `leaf(label="A")` with the ambient context set to the named child
  `"pane"` of the current ambient context; `use_grip(GRIP)` inside `leaf` reads
  from that child. Changed keyword arguments re-render `leaf` in place.
- `use_grip_child_context("pane")` inside a component returns that named child;
  `use_grip_app_context()` returns the ambient context itself.

```python
@pyrolyze
def leaf(label: str) -> None:
    temp = use_grip(TEMP_C)
    Qt.CQLabel(f"{label}: {temp}")

@pyrolyze
def panes() -> None:
    push_grip_context("weather:A", leaf, label="A")
    push_grip_context("weather:B", leaf, label="B")
```

## Host wiring (`main.py`)

Start the app with the backend's `mount_root`. It creates the native host and
the `AppContextStore`, runs updates on the Qt thread (Grip notifies from its
async thread), reconciles the window after each update and mounts the root
component:

```python
from grip_pyrolyze import install_grip_session
from pyrolyze_qt6.native_host import mount_root

model = GuideModel()
root = mount_root(
    guide_app,
    model,
    configure_store=lambda store: install_grip_session(
        store, model.grok, main_presentation_context=model.main_context
    ),
)
try:
    root.host.exec()
finally:
    root.close()
    model.close()
```

1. Build the model. It owns the `Grok`.
2. Call `mount_root(component, *args, configure_store=...)`. Install the Grip
   session in `configure_store`, which runs before the first render.
   `main_presentation_context` defaults to the Grok's own, so it can be left
   out when they are the same. The app keeps ownership of the Grok.
3. Start any `QTimer`s for pushed sources, then run `root.host.exec()`.
4. Shutdown: stop timers, `root.close()` (unmounts the tree, closes app
   contexts and the window), then `grok.close()`.

`mount_root` needs `pyrolyze-qt6` 0.1.2 or later. `pyrolyze_tk.native_host`
has the same `mount_root` for Tk.

### Custom wiring

The demo wires the host by hand because its reconcile step also reconnects
native editors and releases unmounted scopes. Do this only if you need a hook
like that:

1. `host = create_host()` (`pyrolyze_qt6.native_host`).
2. `store = AppContextStore(host_app=host.app)`, then
   `install_grip_session(store, model.grok)`.
3. `ctx = RenderContext(app_context_store=store)`.
4. `ctx.set_flush_poster(post)` where `post` queues onto the UI thread
   (demo `_UiFlushDispatcher`: `Signal` + `QueuedConnection`) and reconciles.
5. Reconcile: `reconcile_window_content(host, ctx.committed_ui())`, plus your
   own steps.
6. `ctx.mount(lambda: root._pyrolyze_meta._func(ctx, dirtyof(model=False), model))`,
   then reconcile. Pass one `name=False` to `dirtyof` for each parameter of
   the root component: the root's arguments never change, and an empty
   `dirtyof()` marks them all as changed, so every re-render of the root
   would also re-run the children that receive them.
7. Shutdown: `ctx.close_app_contexts()`, `host.close()`, then
   `grok.close()`.

## Testing

- Model: call intent methods, read with `grok.query(grip, ctx).get()`
  (`tests/test_demo_runtime.py`).
- Qt: set `QT_QPA_PLATFORM=offscreen` before Qt loads (`tests/conftest.py`),
  render into a real host, find widgets by `objectName`, act, then
  `host.app.processEvents()` (twice in the demo) and assert. Close the host and
  app contexts in `finally`.
- Async outputs: capture flushes with `ctx.set_flush_poster(posted.append)`,
  run them and reconcile on the test thread, and wait with a deadline
  (`tests/test_user_guide_example.py`).
- Stub network fetches with an autouse `monkeypatch` fixture.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `PyrolyzeNotCompiledError` on import | a `#@pyrolyze` module was imported before the compiler hook was installed, or the module lacks the `#@pyrolyze` marker; the message names the cause | import `pyrolyze` (or `grip_pyrolyze`) earlier; put `#@pyrolyze` on line 1 or 2 |
| Value is `None` or default | no provider in the queried lineage, or wrong context | register the tap at or above it; pass the pane context |
| All panes show the same value | parameter read at home, or input registered above the panes | `destination_param_grips`; input atom per pane |
| Output briefly stale after an input change | async parameter delivery | expected; render pending; wait in tests |
| UI never updates | no flush poster, or flush not run on the UI thread | `set_flush_poster` with UI-thread marshalling |
| `RuntimeError: grip-pyrolyze session is not installed; call install_grip_session(...)` | `use_grip` without `ctx`, no pushed context and no session on the store | `install_grip_session(store, grok)` before mounting, or pass `ctx` |
| Component gets an `ExternalStoreRef` instead of a value, and never updates | `use_grip(GRIP, ctx)` used outside an assignment (argument, f-string, condition) | assign it first: `value = use_grip(GRIP, ctx)` |
| `RuntimeError: use_grip() requires a pyrolyze plain-call runtime context` | `use_grip` without `ctx` outside a component, or not as the right-hand side of an assignment | `value = use_grip(GRIP)` inside a component, or `grok.query(...)` |
| `DuplicateGrip` | grip name defined twice | define grips once in a shared module |
| New state every render | contexts or taps created in a component | create them in the model |
| Text field fights typing | controlled `text` during edit, or `textChanged` wired | `text=MISSING` while editing; wire `textEdited` |


## Live theming with authored mounts

The [themed panel example](../examples/themed_panel/panel.py) uses one
`grip_pyrolyze.appearance.Theme` value for both Qt and Tk. Run it from the repository with a matching
PyRolyze checkout and either native backend installed.

```sh
python -m examples.themed_panel qt
python -m examples.themed_panel tk
```

Run with `PYROLYZE_RUNTIME_MODE=direct` or `PYROLYZE_RUNTIME_MODE=transactional`
to select the runtime. Add `--check` to exercise the mounted demo and exit.

The panel emits header, body, and footer widgets as siblings. Its caller uses
the body by default and can send content to the title and footer by name.
`ThemeModel` owns a Grip atom containing the active appearance parameters.
**Larger title** edits one parameter and **Switch preset** replaces the theme.
The routed counter keeps its count through both changes. A second panel uses
native appearance.

The shared fields are foreground and background colors and text size in points.
Qt maps them to widget-scoped stylesheets. Tk uses widget properties for region
backgrounds and label colors and text size. Its buttons use the shared text
size and let the toolkit choose their colors. An app opts in by supplying theme
data to the widgets it wants to style.
