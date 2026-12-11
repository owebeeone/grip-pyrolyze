#@pyrolyze
"""Apply the shared appearance values to individual Tk widgets."""

from collections.abc import Callable

from grip_pyrolyze.appearance import Appearance
from pyrolyze.api import MISSING, advertise_mount, default, pyrolyze
from pyrolyze_tk import TkinterUiLibrary as Tk

from .panel import Widgets, panels
from .theme import ThemeModel


@pyrolyze
def region(_name: str, appearance: Appearance | None) -> None:
    with Tk.CFrame(background=appearance.background if appearance else MISSING):
        advertise_mount("contents", target=default, expose=True)


@pyrolyze
def label(text: str, appearance: Appearance | None) -> None:
    Tk.CLabel(
        text=text,
        background=appearance.background if appearance else MISSING,
        foreground=appearance.foreground if appearance else MISSING,
        font=("TkDefaultFont", appearance.text_pt) if appearance else MISSING,
    )


@pyrolyze
def button(text: str, appearance: Appearance | None, command: Callable[[], None]) -> None:
    # The native Tk button renderer can reserve its foreground and background.
    Tk.CButton(
        text=text,
        font=("TkDefaultFont", appearance.text_pt) if appearance else MISSING,
        on_command=command,
    )


WIDGETS = Widgets(region, label, button)


@pyrolyze
def app(model: ThemeModel) -> None:
    with Tk.CFrame():
        panels(WIDGETS, model)
