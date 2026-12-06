# grip-pyrolyze

Hooks that connect [grip-core-py](https://github.com/owebeeone/grip-py) state
(imported as `grip_core`) to [PyRolyze](https://github.com/owebeeone/pyrolyze)
components.

- **PyPI project name:** `grip-pyrolyze`
- **Import package:** `grip_pyrolyze`
- **License:** LGPL-2.1-or-later (see `LICENSE`)

## Install

With Python 3.12 or newer:

```sh
pip install grip-pyrolyze
```

Install `pyrolyze-qt6` as well to run the Qt example in the user guide.

## What it provides

- `use_grip(grip, ctx=None)`: read an existing grip inside a `@pyrolyze`
  component and re-render when its value changes. It queries the grip through
  the context's `Grok` and subscribes to the resulting drip; it does not create
  taps or store values. Use it as the right-hand side of an assignment:
  `value = use_grip(WEATHER_TEMP_C, pane_ctx)`.
- `install_grip_session(store, grok)`: make a `Grok` available to the hooks of
  every component rendered with that `AppContextStore`.
- `push_grip_context(name, component, **kwargs)`, `use_grip_child_context(name)`
  and `use_grip_app_context()`: render a subtree, or resolve a context, under a
  named child of the ambient grip context, so components can call `use_grip`
  without passing `ctx`.
- `define_grip(...)`: define a grip on the package's default registry.

```python
#@pyrolyze
from grip_pyrolyze import use_grip
from pyrolyze.api import pyrolyze

@pyrolyze
def temperature(pane_ctx) -> None:
    temp = use_grip(WEATHER_TEMP_C, pane_ctx)
    ...
```

```python
from grip_pyrolyze import install_grip_session
from pyrolyze.runtime import AppContextStore, RenderContext

store = AppContextStore(host_app=app)
install_grip_session(store, grok)
ctx = RenderContext(app_context_store=store)
```

## User guide

The [user guide](https://github.com/owebeeone/grip-pyrolyze/blob/main/docs/UserGuide.md)
covers building user interfaces with grip-core-py (imported as `grip_core`),
grip-pyrolyze and PyRolyze together.

## Local development

```bash
git clone git@github.com:owebeeone/grip-pyrolyze.git
cd grip-pyrolyze
pip install -e .
```

## Tests

The tests import the installed `grip_pyrolyze` (editable in development):

```bash
uv run --with pytest --with pytest-cov pytest -q
```

## Build distributions

```bash
uv build
```
