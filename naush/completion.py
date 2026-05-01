"""Bash completion: commands at the first word, paths elsewhere."""

from __future__ import annotations

from prompt_toolkit.completion import (
    Completer,
    Completion,
    ThreadedCompleter,
)
from prompt_toolkit.completion.filesystem import PathCompleter
from prompt_toolkit.document import Document

from .commands import all_commands


class _CommandOrPathCompleter(Completer):
    def __init__(self) -> None:
        self._paths = PathCompleter(expanduser=True)

    def get_completions(self, document: Document, complete_event):
        text = document.text_before_cursor
        word = document.get_word_before_cursor(WORD=True)
        before = text[: len(text) - len(word)]

        # First word on the line and not a path-style token: complete commands.
        if before.strip() == "" and "/" not in word:
            seen: set[str] = set()
            for cmd in sorted(all_commands()):
                if cmd.startswith(word) and cmd not in seen:
                    seen.add(cmd)
                    yield Completion(cmd, start_position=-len(word))
            return

        # Path-complete the trailing word only. PathCompleter treats the entire
        # `text_before_cursor` as a path, so feed it a sub-document.
        sub = Document(word, cursor_position=len(word))
        yield from self._paths.get_completions(sub, complete_event)


def build_completer() -> Completer:
    """Threaded so completion never blocks keystrokes."""
    return ThreadedCompleter(_CommandOrPathCompleter())
