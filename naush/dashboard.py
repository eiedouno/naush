"""Dashboard: sticky header bar + scrollable command/output history."""

from __future__ import annotations

import os
import socket
import time
from dataclasses import dataclass, field

from prompt_toolkit.data_structures import Point
from prompt_toolkit.formatted_text import ANSI, StyleAndTextTuples, to_formatted_text
from prompt_toolkit.layout.containers import HSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.dimension import Dimension as D

from .widgets.base import Widget


_SCROLLBACK = 300


def _trim_scrollback(tokens, max_lines: int):
    total = sum(t.count('\n') for _, t in tokens)
    skip = total - max_lines
    if skip <= 0:
        return tokens
    out = []
    for style, text in tokens:
        if skip <= 0:
            out.append((style, text))
            continue
        nl = text.count('\n')
        if nl <= skip:
            skip -= nl
        else:
            parts = text.split('\n', skip)
            out.append((style, parts[-1]))
            skip = 0
    return out


def _tilde(path: str) -> str:
    home = os.path.expanduser('~')
    if path == home:
        return '~'
    if path.startswith(home + os.sep):
        return '~' + path[len(home):]
    return path


@dataclass
class HistoryEntry:
    command: str
    exit_code: int
    cwd: str = ''
    output: str = ''
    # Parsed once at creation; never re-processed during rendering.
    _output_ft: StyleAndTextTuples = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.output and self.output.strip():
            try:
                self._output_ft = list(
                    to_formatted_text(ANSI(self.output.rstrip('\n') + '\n'))
                )
            except Exception:
                self._output_ft = [('', self.output.rstrip('\n') + '\n')]


class Dashboard(Widget):
    def __init__(self, max_entries: int = 200) -> None:
        self._entries: list[HistoryEntry] = []
        self._max = max_entries
        self._snap_to_bottom = False
        self._history_window: Window | None = None
        self._snap_vs = -1    # vertical_scroll observed during last snap render
        self._line_count = 0  # line count from most recent _render_history call

    def title(self) -> str:
        return 'naush'

    def on_command(self, command: str, exit_code: int, output: str = '', cwd: str = '') -> None:
        if command:
            self._entries.append(HistoryEntry(command, exit_code, cwd, output))
            if len(self._entries) > self._max:
                self._entries = self._entries[-self._max:]
            self._snap_to_bottom = True
            self._snap_vs = -1

    def clear(self) -> None:
        self._entries.clear()
        self._snap_to_bottom = False
        self._snap_vs = -1
        self._line_count = 0

    def container(self):
        self._history_window = Window(
            content=FormattedTextControl(
                self._render_history,
                focusable=False,
                get_cursor_position=self._cursor,
            ),
            wrap_lines=False,
            height=D(weight=1),
            allow_scroll_beyond_bottom=True,
        )
        return HSplit([
            Window(
                content=FormattedTextControl(self._render_header),
                height=1,
                style='class:dashboard.header',
            ),
            self._history_window,
        ])

    # ----------------------------------------------------------------- scroll

    def _cursor(self) -> Point:
        vs = self._history_window.vertical_scroll if self._history_window else 0
        if self._snap_to_bottom:
            if self._snap_vs != -1 and vs < self._snap_vs:
                # vertical_scroll decreased — user scrolled up, stop snapping
                self._snap_to_bottom = False
            else:
                # Keep flag alive across multiple create_content() calls per render
                # cycle (preferred_height + write_to_screen both call it).
                self._snap_vs = vs
                return Point(x=0, y=self._line_count)
        return Point(x=0, y=vs)

    # ----------------------------------------------------------------- render

    def _render_header(self):
        user = os.environ.get('USER') or os.environ.get('LOGNAME') or 'user'
        host = socket.gethostname()
        cwd = _tilde(os.getcwd())
        return [
            ('class:dashboard.user',   f' {user}'),
            ('class:dashboard.at',     '@'),
            ('class:dashboard.host',   host),
            ('class:dashboard.header', '  '),
            ('class:dashboard.cwd',    cwd),
            ('class:dashboard.header', '  '),
            ('class:dashboard.time',   time.strftime('%H:%M:%S')),
            ('class:dashboard.header', ' '),
        ]

    def _render_history(self):
        if not self._entries:
            result = [
                ('', '\n'),
                ('class:dashboard.welcome',     '  naush\n'),
                ('class:dashboard.welcome.dim', '  bash, but it\'s a cozy dashboard.\n\n'),
                ('class:dashboard.welcome.dim', '  Tab completes  ·  Ctrl-D exits\n'),
                ('class:dashboard.welcome.dim', '  For more keybinds press ?\n'),
            ]
            self._line_count = sum(t.count('\n') for _, t in result)
            return result

        result = []
        for entry in self._entries:
            arrow_style = (
                'class:history.cmd.bar.ok' if entry.exit_code == 0
                else 'class:history.cmd.bar.fail'
            )
            cwd_display = _tilde(entry.cwd) if entry.cwd else '~'

            result += [
                ('class:history.cmd.bar',      ' '),
                ('class:history.cmd.bar.path', f' {cwd_display} '),
                ('class:history.cmd.bar',      ' '),
                (arrow_style,                  '❯'),
                ('class:history.cmd.bar',      '  '),
                ('class:history.cmd.bar.cmd',  entry.command),
            ]
            if entry.exit_code != 0:
                result.append(('class:history.cmd.bar.fail', f'  [{entry.exit_code}]'))
            result.append(('class:history.cmd.bar', ' \n'))

            if entry._output_ft:
                result.extend(entry._output_ft)
                result.append(('', '\n'))

        result = _trim_scrollback(result, _SCROLLBACK)
        # Counted here so _cursor() (called right after in create_content()) has
        # the correct last-line index without needing 999_999 as a sentinel.
        self._line_count = sum(t.count('\n') for _, t in result)
        return result
