"""Key bindings for the prompt."""

from __future__ import annotations

from prompt_toolkit.filters import Condition, completion_is_selected
from prompt_toolkit.key_binding import KeyBindings


def build_keybindings(app) -> KeyBindings:
    kb = KeyBindings()

    buffer_empty = Condition(lambda: not app.buffer.text)

    @kb.add("backspace")
    def _(event):
        """Delete both quotes if the cursor is caught between them."""
        b = event.current_buffer
        a = ["'", '"']
    
        # 1. Check if we are between a matching pair
        if (b.document.char_before_cursor in a and 
            b.document.current_char == b.document.char_before_cursor):
            
            # Remove the quote to the right (the 'current_char')
            b.delete(count=1)

        b.delete_before_cursor(count=1)

    @kb.add('"')
    def _(event):
        """Insert a pair of quotes and move the cursor between them."""

        if event.current_buffer.document.current_char == '"':
            event.current_buffer.cursor_position += 1
        else:
            event.current_buffer.insert_text('""')
            event.current_buffer.cursor_position -= 1
            
    @kb.add("'")
    def _(event):
        """Insert a pair of quotes and move the cursor between them."""

        if event.current_buffer.document.current_char == "'":
            event.current_buffer.cursor_position += 1
        else:
            event.current_buffer.insert_text("''")
            event.current_buffer.cursor_position -= 1


    @kb.add("?", filter=buffer_empty)
    def _(event):
        app.show_help = not app.show_help

    @kb.add("c-d", filter=buffer_empty)
    def _(event):
        event.app.exit(result=None)

    @kb.add("c-c")
    def _(event):
        # Cancel the current line. Don't add to history.
        app.buffer.reset()

    # @kb.add("c-h")
    # def _(event):
    #     event.current_buffer.cursor_position -= 1

    @kb.add("c-l")
    def _(event):
        event.current_buffer.cursor_position += 1

    @kb.add("c-j")
    def _(event):
        b = event.current_buffer
        if b.complete_state:
            b.complete_next()
        else:
            b.start_completion(select_first=True)

    @kb.add("c-k")
    def _(event):
        b = event.current_buffer
        if b.complete_state:
            b.complete_previous()
        else:
            b.start_completion(select_first=False)

    @kb.add("c-a")
    def _(event):
        event.current_buffer.cursor_position = 999999

    @kb.add("tab")
    def _(event):
        b = event.current_buffer
        if b.complete_state:
            b.complete_next()
        else:
            b.start_completion(select_first=True)

    @kb.add("s-tab")
    def _(event):
        b = event.current_buffer
        if b.complete_state:
            b.complete_previous()
        else:
            b.start_completion(select_first=False)

    @kb.add("escape", eager=True)
    def _(event):
        b = event.current_buffer
        if b.complete_state:
            b.cancel_completion()
        elif app.show_help:
            app.show_help = False

    # If a completion is highlighted when Enter is pressed, accept the line
    # (the completion text is already in the buffer) and close the menu.
    @kb.add("enter", filter=completion_is_selected)
    def _(event):
        event.current_buffer.complete_state = None
        event.current_buffer.validate_and_handle()

    @kb.add("c-\\")
    def _(event):
        """Shift+Enter: Insert a newline into the buffer."""
        event.current_buffer.insert_text("\n")

    @kb.add("enter")
    def _(event):
        """Enter: Validate and handle (send to bash)."""
        event.current_buffer.validate_and_handle()

    return kb
