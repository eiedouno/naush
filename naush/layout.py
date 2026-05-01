"""Top: dashboard widget. Bottom: prompt. Floating: completion menu (expands upward)."""

from __future__ import annotations

import os

from prompt_toolkit.layout import Layout
from prompt_toolkit.layout.containers import (
    Float,
    FloatContainer,
    HSplit,
    Window,
)
from prompt_toolkit.layout.controls import BufferControl
from prompt_toolkit.layout.dimension import Dimension as D
from prompt_toolkit.layout.menus import CompletionsMenu

from .widgets.help import build_help_float


def _tilde(path: str) -> str:
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def _prompt_prefix(app):
    """Left-side prompt: cwd + arrow. Arrow turns red on previous failure."""
    cwd = _tilde(os.getcwd())
    arrow_style = (
        "class:prompt" if app.last_exit_code == 0 else "class:prompt.error"
    )
    return [
        ("class:prompt.cwd", cwd),
        (arrow_style, " ❯ "),
    ]


def build_layout(app) -> Layout:
    prompt_window = Window(
        content=BufferControl(buffer=app.buffer, lexer=app.lexer),
        height=D(min=1),
        dont_extend_height=True,
        wrap_lines=True,
        get_line_prefix=lambda *_: _prompt_prefix(app),
    )

    body = HSplit([
        app.dashboard.container(),
        Window(height=1, char="─", style="class:separator"),
        prompt_window,
    ])

    root = FloatContainer(
        content=body,
        floats=[
            # ycursor=True positions the menu vertically near the cursor.
            # Since the prompt is at the bottom, the menu naturally expands
            # upward as more completions appear (capped at max_height).
            Float(
                xcursor=True,
                ycursor=True,
                content=CompletionsMenu(max_height=12, scroll_offset=1),
            ),
            Float(
                content=build_help_float(app),
            ),
        ],
    )

    return Layout(root, focused_element=prompt_window)
