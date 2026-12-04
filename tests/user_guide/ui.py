#@pyrolyze
"""PyRolyze components for the user guide example."""

from __future__ import annotations

from grip_pyrolyze import use_grip
from pyrolyze.api import keyed, pyrolyze
from pyrolyze_qt6.generated_library import PySide6UiLibrary as Qt

from .model import GuideModel


@pyrolyze
def weather_column(model: GuideModel, column: str) -> None:
    context = model.columns[column]
    location = use_grip(model.grips.LOCATION, context)
    temp = use_grip(model.grips.TEMP_C, context)
    Qt.CQLabel(
        f"{location}: {'-' if temp is None else temp}C",
        objectName=f"weather:{column}",
    )


@pyrolyze
def guide_app(model: GuideModel) -> None:
    with Qt.CQMainWindow(windowTitle="User Guide Example"):
        with Qt.CQWidget(objectName="weather:central"):
            with Qt.CQVBoxLayout():
                for column in keyed(tuple(model.columns), key=lambda name: name):
                    weather_column(model, column)
