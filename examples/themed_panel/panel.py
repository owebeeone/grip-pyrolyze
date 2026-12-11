#@pyrolyze
"""The authored layout and its callers are shared by both native backends."""

from collections.abc import Callable
from dataclasses import dataclass

from grip_pyrolyze import use_grip
from grip_pyrolyze.appearance import Appearance, Theme
from pyrolyze.api import ComponentRef, advertise_mount, mount, mount_key, pyrolyze, use_effect, use_state

from .theme import PANEL_THEME, ThemeModel


@dataclass(frozen=True)
class Widgets:
    region: ComponentRef[[str, Appearance | None]]
    label: ComponentRef[[str, Appearance | None]]
    button: ComponentRef[[str, Appearance | None, Callable[[], None]]]


@pyrolyze
def panel(widgets: Widgets, theme: Theme | None) -> None:
    region: ComponentRef[[str, Appearance | None]] = widgets.region
    with region("header", theme.header if theme else None):
        advertise_mount("title", target=mount_key("contents"), expose=True)
    with region("body", theme.body if theme else None):
        advertise_mount("main", target=mount_key("contents"), default=True, expose=True)
    with region("footer", theme.footer if theme else None):
        advertise_mount("footer", target=mount_key("contents"), expose=True)


@pyrolyze
def counter(widgets: Widgets, appearance: Appearance | None, model: ThemeModel) -> None:
    button: ComponentRef[[str, Appearance | None, Callable[[], None]]] = widgets.button
    count, set_count = use_state(0)
    use_effect(model.observe_counter, deps=())
    button(f"Count {count}", appearance, lambda: set_count(count + 1))


@pyrolyze
def themed_panel(widgets: Widgets, model: ThemeModel) -> None:
    theme = use_grip(PANEL_THEME)
    label: ComponentRef[[str, Appearance | None]] = widgets.label
    button: ComponentRef[[str, Appearance | None, Callable[[], None]]] = widgets.button
    with panel(widgets, theme):
        with mount(mount_key("title")):
            label("Grip theme", theme.heading if theme else None)
            button("Larger title", theme.action if theme else None, model.enlarge_heading)
        label("Main content", theme.text if theme else None)
        counter(widgets, theme.action if theme else None, model)
        with mount(mount_key("footer")):
            button("Switch preset", theme.action if theme else None, model.switch_preset)


@pyrolyze
def panels(widgets: Widgets, model: ThemeModel) -> None:
    label: ComponentRef[[str, Appearance | None]] = widgets.label
    themed_panel(widgets, model)
    with panel(widgets, None):
        with mount(mount_key("title")):
            label("Native appearance", None)
        label("This panel uses toolkit defaults.", None)
