"""Floating keybindings overlay — toggled by ? when the prompt is empty."""

from __future__ import annotations

from prompt_toolkit.filters import Condition
from prompt_toolkit.layout.containers import ConditionalContainer, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.dimension import Dimension as D
from prompt_toolkit.widgets import Frame

_BINDINGS = [
    ("?",         "toggle this help"),
    ("Enter",     "execute command"),
    ("Tab/C-j",   "next completion"),
    ("S-Tab/C-k", "prev completion"),
    ("C-a",       "jump to end"),
    ("C-l",       "cursor right"),
    ("C-c",       "clear line"),
    ("C-d",       "exit naush"),
    ("C-\\",      "insert newline"),
    ("Esc",       "close menu / help"),
]

_KEY_W = max(len(k) for k, _ in _BINDINGS)
_INNER_W = 9 + _KEY_W + 2 + max(len(d) for _, d in _BINDINGS)


def build_help_float(app) -> ConditionalContainer:
    def get_text():
        tokens = []
        # Add newline
        tokens += [('', '\n'),('', '')]
        for key, desc in _BINDINGS:
            tokens += [
                ("class:help.key",  f"  {key:<{_KEY_W}}      "),
                ("class:help.desc", f"{desc}\n"),
            ]
        return tokens

    return ConditionalContainer(
        content=Frame(
            body=Window(
                content=FormattedTextControl(get_text),
                width=D(preferred=_INNER_W),
            ),
            title=" keybindings ",
            style="class:help.frame",
        ),
        filter=Condition(lambda: app.show_help),
    )
