#@pyrolyze
"""Apply the shared appearance values to individual Qt widgets."""

from collections.abc import Callable

from grip_pyrolyze.appearance import Appearance
from pyrolyze.api import advertise_mount, default, pyrolyze
from pyrolyze_qt6 import PySide6UiLibrary as Qt

from .panel import Widgets, panels
from .theme import ThemeModel


def stylesheet(appearance: Appearance | None) -> str:
    if appearance is None:
        return ""
    return (
        f"background-color: {appearance.background};"
        f"color: {appearance.foreground};"
        f"font-size: {appearance.text_pt}pt;"
    )


@pyrolyze
def region(name: str, appearance: Appearance | None) -> None:
    # The object selector keeps the region's colors on its own surface.
    with Qt.CQWidget(objectName=name, styleSheet=f"#{name} {{ {stylesheet(appearance)} }}"):
        with Qt.CQVBoxLayout():
            advertise_mount("contents", target=default, expose=True)


@pyrolyze
def label(text: str, appearance: Appearance | None) -> None:
    Qt.CQLabel(text, styleSheet=stylesheet(appearance))


@pyrolyze
def button(text: str, appearance: Appearance | None, command: Callable[[], None]) -> None:
    Qt.CQPushButton(text, styleSheet=stylesheet(appearance), on_clicked=lambda: command())


WIDGETS = Widgets(region, label, button)


@pyrolyze
def app(model: ThemeModel) -> None:
    with Qt.CQWidget(windowTitle="Grip themed panel"):
        with Qt.CQVBoxLayout():
            panels(WIDGETS, model)
