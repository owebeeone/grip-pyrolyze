"""Grip model for the user guide example: one shared tap, many destinations.

Mirrors the weather columns in the grip-py-demo repository
(``src/grip_pyrolyze_demo/demo_runtime.py``): a single tap registered high in
the context graph reads ``LOCATION`` as a destination parameter, while each
column context registers its own ``LOCATION`` atom tap.
"""

from __future__ import annotations

from grip_core import AtomValueTap, Grip, GripContext, Grok, create_atom_value_tap, create_function_tap

from grip_pyrolyze import GRIP_DEFAULT_REGISTRY, define_grip, use_grip_child_context


class GuideGrips:
    """Grips defined once, at import time, as class-level constants."""

    LOCATION: Grip[str] = define_grip("UserGuide.Location", "")
    TEMP_C: Grip[float | None] = define_grip("UserGuide.TempC", value_type=float)


TEMPERATURES: dict[str, float] = {"Sydney": 22.0, "Melbourne": 15.0, "Paris": 9.0}


class GuideModel:
    """Owns the Grok, registers taps, and exposes intent methods for the UI."""

    def __init__(self) -> None:
        self.grips = GuideGrips
        self.grok = Grok(GRIP_DEFAULT_REGISTRY)
        self.main_context: GripContext = self.grok.main_presentation_context

        # Shared provider: registered once at the home context, serves every
        # destination below it. LOCATION is read from each destination.
        self.temperature_tap = create_function_tap(
            provides=[GuideGrips.TEMP_C],
            destination_param_grips=[GuideGrips.LOCATION],
            compute=lambda args: {
                GuideGrips.TEMP_C: TEMPERATURES.get(args.get_destination_param(GuideGrips.LOCATION)),
            },
        )
        self.grok.main_home_context.register_tap(self.temperature_tap)

        # Per-destination inputs: one named child context per column, each with
        # its own LOCATION atom. Consumers query TEMP_C at these contexts.
        self.columns: dict[str, GripContext] = {}
        self.location_taps: dict[str, AtomValueTap] = {}
        for column, city in (("A", "Sydney"), ("B", "Melbourne")):
            context = use_grip_child_context(f"weather:{column}", ctx=self.main_context)
            location_tap = create_atom_value_tap(GuideGrips.LOCATION, initial=city)
            context.register_tap(location_tap)
            self.columns[column] = context
            self.location_taps[column] = location_tap

    def set_location(self, column: str, location: str) -> None:
        """UI intent: write to the column's input tap, never to the output."""
        self.location_taps[column].set(location)

    def close(self) -> None:
        self.grok.close()
