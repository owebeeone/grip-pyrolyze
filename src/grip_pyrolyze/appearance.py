"""Portable appearance values for a theme-aware panel.

Applications can keep a Theme in Grip and pass these values to the widgets
that opt in. Adapters apply the fields their native toolkit supports.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Appearance:
    background: str
    foreground: str
    text_pt: int = 12


@dataclass(frozen=True, slots=True)
class Theme:
    header: Appearance
    body: Appearance
    footer: Appearance
    heading: Appearance
    text: Appearance
    action: Appearance
