"""Widget protocol for the dashboard area.

Anything plugged into the top half of naush — the current Dashboard, a future
file explorer, a git status pane, a logs viewer — implements this interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout.containers import AnyContainer


class Widget(ABC):
    @abstractmethod
    def container(self) -> AnyContainer:
        """The prompt_toolkit container rendered for this widget."""

    def title(self) -> str:
        return self.__class__.__name__

    def key_bindings(self) -> KeyBindings | None:
        """Optional widget-scoped key bindings, merged when this widget is active."""
        return None

    def on_command(self, command: str, exit_code: int) -> None:
        """Called after each shell command finishes. Override if interested."""
