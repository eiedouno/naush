"""The naush Application: prompt loop with terminal handoff between commands."""

from __future__ import annotations

import os

from prompt_toolkit.application import Application
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.enums import EditingMode
from prompt_toolkit.history import FileHistory

from .completion import build_completer
from .dashboard import Dashboard
from .executor import run_command
from .keys import build_keybindings
from .layout import build_layout
from .lexer import NaushLexer
from .styles import naush_style

HISTORY_PATH = os.path.expanduser("~/.local/share/naush/history")


class NaushApp:
    def __init__(self) -> None:
        os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
        self.history = FileHistory(HISTORY_PATH)
        self.dashboard = Dashboard()
        self.last_exit_code: int = 0
        self.show_help: bool = False

        self.lexer = NaushLexer()
        self.buffer = Buffer(
            multiline=True,
            completer=build_completer(),
            history=self.history,
            auto_suggest=AutoSuggestFromHistory(),
            complete_while_typing=True,
            accept_handler=self._on_accept,
        )

        self.app: Application = Application(
            layout=build_layout(self),
            key_bindings=build_keybindings(self),
            full_screen=True,
            style=naush_style(),
            mouse_support=True,
            editing_mode=EditingMode.EMACS,
            enable_page_navigation_bindings=False,
            erase_when_done=True,
        )

        # Suppress alternate-screen entry/exit.  The renderer still tracks
        # `_in_alternate_screen` internally, but the ESC[?1049h / ESC[?1049l
        # bytes are never sent to the terminal — so naush and any program
        # we hand off to (vim, nvim, …) all share the main screen and can't
        # leave each other's mode/state stuck in a buffer that the next
        # owner never reads.
        self.app.output.enter_alternate_screen = lambda: None
        self.app.output.quit_alternate_screen = lambda: None

    def _on_accept(self, buffer: Buffer) -> bool:
        # Exit the renderer's alternate-screen so the next command owns the tty.
        self.app.exit(result=buffer.text)
        return False

    def run(self) -> None:
        while True:
            self.buffer.reset()
            try:
                command = self.app.run()
            except KeyboardInterrupt:
                continue
            except EOFError:
                return
            if command is None:
                return
            stripped = command.strip()
            if not stripped:
                continue
            if stripped == 'clear':
                self.dashboard.clear()
                self.last_exit_code = 0
                continue
            cwd = os.getcwd()
            try:
                self.last_exit_code, output = run_command(command)
            except SystemExit:
                return
            self.dashboard.on_command(stripped, self.last_exit_code, output, cwd=cwd)
