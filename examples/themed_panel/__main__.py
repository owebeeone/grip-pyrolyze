"""Run with python -m examples.themed_panel qt or tk."""

import argparse
from time import monotonic, sleep

import pyrolyze  # Install the compiler import hook before importing the components.

from .theme import DAY, NIGHT, ThemeModel


def _check(root, backend: str, model: ThemeModel) -> None:
    if backend == "qt":
        from PySide6.QtWidgets import QLabel, QPushButton

        def widgets():
            return {item.text(): item for item in (*root.widget.findChildren(QLabel), *root.widget.findChildren(QPushButton))}

        def pump():
            root.host.app.processEvents()

        def press(button):
            button.click()

        def appearance(widget):
            return widget.styleSheet()

        def body_of(widget):
            return widget.parentWidget()

        def children(region):
            layout = region.layout()
            return [layout.itemAt(index).widget() for index in range(layout.count())]

        def check_surface(widget, region):
            assert region.background in widget.styleSheet()

        def check_button(widget, action):
            assert action.background in widget.styleSheet()
            assert action.foreground in widget.styleSheet()
            assert f"{action.text_pt}pt" in widget.styleSheet()
    else:
        import tkinter as tk
        from _tkinter import DONT_WAIT

        def widgets():
            def walk(parent):
                for child in parent.winfo_children():
                    if isinstance(child, (tk.Label, tk.Button)):
                        yield child
                    yield from walk(child)

            return {item.cget("text"): item for item in walk(root.widget)}

        def pump():
            while root.host.root.tk.dooneevent(DONT_WAIT):
                pass

        def press(button):
            button.invoke()

        def appearance(widget):
            return (widget.cget("background"), str(widget.cget("font")))

        def body_of(widget):
            return widget.master

        def children(region):
            return region.pack_slaves()

        def check_surface(widget, region):
            assert widget.cget("background") == region.background

        def check_button(widget, action):
            assert widget.tk.splitlist(widget.cget("font"))[-1] == str(action.text_pt)

    def settle(condition):
        deadline = monotonic() + 3
        while monotonic() < deadline:
            pump()
            if condition(widgets()):
                return
            sleep(0.01)
        raise AssertionError(f"demo state did not settle: {list(widgets())}")

    def title_has(items, color, size):
        return all(
            any(value in entry for entry in appearance(items["Grip theme"]))
            if backend == "tk" else value in appearance(items["Grip theme"])
            for value in (color, str(size))
        )

    def check_body(items, count, theme):
        button = items[f"Count {count}"]
        body = body_of(button)
        assert body_of(items["Main content"]) is body
        assert children(body) == [items["Main content"], button]
        check_surface(body, theme.body)
        check_button(button, theme.action)
        assert model.counter_lifetime == ["mount"]
        return body

    initial = widgets()
    first_body = check_body(initial, 0, DAY)
    peer_style = appearance(initial["Native appearance"])
    assert title_has(initial, DAY.heading.background, 18)
    press(initial["Count 0"])
    settle(lambda items: "Count 1" in items)
    press(widgets()["Larger title"])
    settle(lambda items: title_has(items, DAY.heading.background, 20))
    assert check_body(widgets(), 1, DAY) is first_body
    press(widgets()["Switch preset"])
    settle(lambda items: title_has(items, NIGHT.heading.background, 18))
    final = widgets()
    assert check_body(final, 1, NIGHT) is first_body
    assert appearance(final["Native appearance"]) == peer_style


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=("qt", "tk"))
    parser.add_argument("--check", action="store_true", help="exercise the mounted demo and exit")
    options = parser.parse_args()
    if options.backend == "qt":
        from pyrolyze_qt6.native_host import mount_root

        from .qt import app
    else:
        from pyrolyze_tk.native_host import mount_root

        from .tk import app

    model = ThemeModel()
    try:
        root = mount_root(app, model, configure_store=model.configure_store)
        try:
            if options.check:
                _check(root, options.backend, model)
            elif options.backend == "qt":
                root.host.exec()
            else:
                root.host.run()
        finally:
            root.close()
        if options.check:
            assert model.counter_lifetime == ["mount", "cleanup"]
    finally:
        model.grok.close()


if __name__ == "__main__":
    main()
