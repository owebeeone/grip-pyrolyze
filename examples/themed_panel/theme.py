"""One theme value shared by the Qt and Tk adapters."""

from collections.abc import Callable
from dataclasses import replace

from grip_core import Grip, Grok, create_atom_value_tap
from pyrolyze.runtime.app_context import AppContextStore

from grip_pyrolyze import GRIP_DEFAULT_REGISTRY, define_grip, install_grip_session
from grip_pyrolyze.appearance import Appearance, Theme


DAY = Theme(
    Appearance("#dbeafe", "#172554"),
    Appearance("#eff6ff", "#172554"),
    Appearance("#dbeafe", "#172554"),
    Appearance("#dbeafe", "#172554", 18),
    Appearance("#eff6ff", "#172554"),
    Appearance("#1d4ed8", "#ffffff"),
)
NIGHT = Theme(
    Appearance("#1e293b", "#e2e8f0"),
    Appearance("#0f172a", "#e2e8f0"),
    Appearance("#1e293b", "#e2e8f0"),
    Appearance("#1e293b", "#f8fafc", 18),
    Appearance("#0f172a", "#e2e8f0"),
    Appearance("#67e8f9", "#083344", 13),
)
PANEL_THEME: Grip[Theme | None] = define_grip("ThemedPanel.Theme", value_type=Theme)


class ThemeModel:
    def __init__(self) -> None:
        self.grok = Grok(GRIP_DEFAULT_REGISTRY)
        self.theme = DAY
        self.night = False
        self.counter_lifetime: list[str] = []
        self.tap = create_atom_value_tap(PANEL_THEME, initial=self.theme)
        self.grok.main_home_context.register_tap(self.tap)

    def configure_store(self, store: AppContextStore) -> None:
        install_grip_session(store, self.grok)

    def observe_counter(self) -> Callable[[], None]:
        self.counter_lifetime.append("mount")
        return lambda: self.counter_lifetime.append("cleanup")

    def switch_preset(self) -> None:
        self.night = not self.night
        self.theme = NIGHT if self.night else DAY
        self.tap.set(self.theme)

    def enlarge_heading(self) -> None:
        heading = self.theme.heading
        self.theme = replace(self.theme, heading=replace(heading, text_pt=heading.text_pt + 2))
        self.tap.set(self.theme)
