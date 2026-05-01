# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Setup and running

```bash
python -m venv .venv && .venv/bin/pip install -e .
.venv/bin/naush          # run naush
python -m naush          # alternative (from project root with venv active)
```

There are no tests or linter configs yet. Smoke-test changes with:

```bash
.venv/bin/python -c "from naush.app import NaushApp; NaushApp()"
```

## Architecture

naush is a full-screen TUI built on **prompt_toolkit** (not textual). The layout is permanent alternate-screen: header + scrollable history on top, a `─` separator, prompt at the bottom.

### Main loop lifecycle

`NaushApp.__init__` constructs everything once: a single `Buffer`, `NaushLexer`, `Dashboard`, and `prompt_toolkit.Application`. The `run()` method loops:

1. `app.run()` blocks in the alternate screen while the user types.
2. Enter fires `_on_accept`, which calls `app.exit(result=command)` — this **leaves the alternate screen** and returns the command string.
3. `run_command(command)` executes in the real terminal (alternate screen is gone at this point).
4. `app.run()` is called again, re-entering the alternate screen with updated history.

The same `Application` instance is reused across iterations — prompt_toolkit supports multiple `run()` calls on one `Application`.

### executor.py — PTY runner and interactive detection

All non-builtin commands run inside a pseudo-terminal via `pty.openpty()` so programs see a real TTY and emit ANSI colors. The runner:

- Echoes subprocess output live to the real terminal (visible while the alt-screen is gone).
- Buffers the same output for return to the caller (stored in `Dashboard` history).
- Watches for `ESC[?1049h` (alternate-screen enter) across chunk boundaries. On detection, it switches to full passthrough: stdin is set raw and all I/O is relayed directly so interactive TUIs (vim, yazi, htop, …) get the terminal completely. Their output is **not** captured.
- `cd`, `export`, `unset`, `exit` are handled in-process before any fork so they affect the parent's environment.

### dashboard.py — history pane and auto-scroll

`Dashboard` stores a list of `HistoryEntry(command, exit_code, output)`. The history `Window` uses `FormattedTextControl` with `get_cursor_position=self._cursor`. The `_cursor()` method returns `Point(x=0, y=999_999)` (forces scroll-to-bottom) exactly once per new entry — the `_snap_to_bottom` flag is consumed on the first render. After that it returns `None`, preserving the user's mouse-scroll position until the next command.

ANSI color sequences captured from the PTY are rendered via `prompt_toolkit.formatted_text.ANSI` and passed directly to `FormattedTextControl`.

### lexer.py — validation overlay

`NaushLexer` wraps `PygmentsLexer(BashLexer)`. After Pygments tokenizes a line, it finds the first non-whitespace, non-`NAME=value` token and overrides its style with `class:command.valid` (green) or `class:command.invalid` (red) depending on whether the word resolves to a builtin or a PATH executable.

### completion.py — command vs. path split

`_CommandOrPathCompleter` checks whether the cursor is on the first word of the line:
- First word with no `/`: yields sorted command names from `all_commands()`.
- Otherwise: delegates to `PathCompleter`, but passes a **sub-document** containing only the trailing word (PathCompleter treats the entire `text_before_cursor` as the path; giving it the full line would produce no matches).

Wrapped in `ThreadedCompleter` so PATH scanning never blocks keystrokes.

### commands.py — PATH cache

`discover_path_commands()` scans each directory in `PATH` with `os.scandir`. Results are cached in a module-level tuple `(timestamp, frozenset, path_str)` with a 30-second TTL, protected by a `threading.Lock`. The cache invalidates automatically when `PATH` changes.

### widgets/base.py — extension point

`Widget` is the ABC for anything that occupies the top half of the screen. `Dashboard` is the only implementation today. A future file explorer, git-status pane, or log viewer implements `container() -> AnyContainer` and optionally `key_bindings()` and `on_command()`. `NaushApp` holds one active widget (`self.dashboard`) whose `container()` is embedded in the layout during `__init__`.

### styles.py

All colors are Tokyo Night–inspired. Style class names used across the codebase:
- `command.valid` / `command.invalid` — prompt lexer overlay
- `history.cmd.ok` / `history.cmd.fail` — history command headers
- `dashboard.*` — header bar tokens
- `prompt` / `prompt.cwd` / `prompt.error` — bottom prompt prefix
- Standard prompt_toolkit names (`completion-menu.*`, `auto-suggestion`) are also overridden here.
