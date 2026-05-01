"""PATH command discovery and validation, with caching."""

from __future__ import annotations

import os
import threading
import time
from typing import Iterable

# Common bash builtins. Used as a fast pre-filter before scanning PATH.
BASH_BUILTINS: frozenset[str] = frozenset({
    "alias", "bg", "bind", "break", "builtin", "caller", "case", "cd",
    "command", "compgen", "complete", "compopt", "continue", "coproc",
    "declare", "dirs", "disown", "do", "done", "echo", "elif", "else",
    "enable", "esac", "eval", "exec", "exit", "export", "false", "fc",
    "fg", "fi", "for", "function", "getopts", "hash", "help", "history",
    "if", "in", "jobs", "kill", "let", "local", "logout", "mapfile",
    "popd", "printf", "pushd", "pwd", "read", "readarray", "readonly",
    "return", "select", "set", "shift", "shopt", "source", "suspend",
    "test", "then", "time", "times", "trap", "true", "type", "typeset",
    "ulimit", "umask", "unalias", "unset", "until", "wait", "while",
})

_CACHE_TTL_SECONDS = 30.0
_lock = threading.Lock()
_cache: tuple[float, frozenset[str], str] | None = None


def _scan_path(path: str) -> frozenset[str]:
    found: set[str] = set()
    for d in path.split(os.pathsep):
        if not d:
            continue
        try:
            with os.scandir(d) as it:
                for entry in it:
                    name = entry.name
                    if not name or name[0] == ".":
                        continue
                    try:
                        if entry.is_file(follow_symlinks=True) and os.access(
                            entry.path, os.X_OK
                        ):
                            found.add(name)
                    except OSError:
                        continue
        except OSError:
            continue
    return frozenset(found)


def discover_path_commands() -> frozenset[str]:
    """Return executables found on PATH, cached for a short TTL."""
    global _cache
    path = os.environ.get("PATH", "")
    now = time.monotonic()
    with _lock:
        if _cache is not None:
            cached_at, names, cached_path = _cache
            if cached_path == path and now - cached_at < _CACHE_TTL_SECONDS:
                return names
    names = _scan_path(path)
    with _lock:
        _cache = (now, names, path)
    return names


def all_commands() -> Iterable[str]:
    """Iterable union of builtins and PATH commands (deduplicated)."""
    return BASH_BUILTINS | discover_path_commands()


def is_valid_command(name: str) -> bool:
    """True if `name` is a builtin, on PATH, or an executable path."""
    if not name:
        return False
    if name in BASH_BUILTINS:
        return True
    if "/" in name:
        return os.path.isfile(name) and os.access(name, os.X_OK)
    return name in discover_path_commands()
