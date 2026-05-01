"""Bash syntax highlighting with first-command validation overlay."""

from __future__ import annotations

import re

from prompt_toolkit.document import Document
from prompt_toolkit.lexers import Lexer, PygmentsLexer
from pygments.lexers.shell import BashLexer

from .commands import is_valid_command

_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def parse_first_command(text: str) -> str:
    """Return the command word — the first non-assignment, non-comment token."""
    stripped = text.lstrip()
    if not stripped or stripped.startswith("#"):
        return ""
    for part in stripped.split():
        if _ASSIGN_RE.match(part):
            continue
        return part
    return ""


class NaushLexer(Lexer):
    """Pygments BashLexer + green/red overlay for the command word."""

    def __init__(self) -> None:
        self._inner = PygmentsLexer(BashLexer)

    def lex_document(self, document: Document):
        get_inner_line = self._inner.lex_document(document)
        cmd = parse_first_command(document.text)
        if not cmd:
            return get_inner_line
        overlay = (
            "class:command.valid" if is_valid_command(cmd) else "class:command.invalid"
        )

        # Quotes
        text = document.text
        quote_overrides = [None] * len(text)
        i = 0
        while i < len(text):
            if text [i] == '"':
                start = i
                end = text.find('"', i + 1)
                if end == -1:
                    # Unblocked
                    for j in range(start, len(text)):
                        quote_overrides[j] = "class:quote.open"
                    break
                else:
                    # Blocked
                    for j in range(start, end + 1):
                        quote_overrides[j] = "class:quote.closed"
                    i = end + 1
                    continue
            i += 1

        def get_line(lineno: int):
            raw = list(get_inner_line(lineno))
            line_start = sum(len(document.lines[i]) + 1 for i in range(lineno))

            # Pass 1: apply quote overrides to all lines
            quoted = []
            offset = line_start
            for style, fragment in raw:
                q = quote_overrides[offset] if offset < len(quote_overrides) else None
                quoted.append((q if q else style, fragment))
                offset += len(fragment)

            if lineno != 0:
                return quoted

            # Pass 2 (line 0 only): overlay command-word validity on top of quotes
            out = []
            replaced = False
            for style, fragment in quoted:
                if replaced:
                    out.append((style, fragment))
                    continue
                stripped = fragment.strip()
                if not stripped:
                    out.append((style, fragment))
                    continue
                if _ASSIGN_RE.match(stripped):
                    out.append((style, fragment))
                    continue
                out.append((overlay, fragment))
                replaced = True
            return out

        return get_line
