"""Persistent bash subprocess inside a PTY.

A single ``bash --noediting --rcfile ~/.bashrc -i`` is started on first
use and reused for every command.  Each command is sent over the PTY
master and we read back until two unique sentinels are observed: an
exit-code line emitted by ``printf`` and the next prompt (PS1 is set
to a unique marker string at startup).

``--noediting`` disables readline, which avoids interactive bash
emitting OSC color queries that we would otherwise have to consume.
``TIOCSCTTY`` in the child makes the slave PTY bash's controlling
terminal so bash can run job control without "cannot set terminal
process group" warnings.

Builtins (``cd``, ``export``, ``unset``, ``clear``, ``exit``) are
handled in-process before reaching bash.  Each command sent to bash is
prefixed with ``cd <naush-cwd>`` so bash's working directory stays in
sync with naush's.

Interactive full-screen programs (vim, htop, …) are detected when they
emit ``ESC[?1049h``.  At that moment I/O is relayed transparently and
we let the program own the terminal until it exits.
"""

from __future__ import annotations

import atexit
import fcntl
import os
import pty
import re
import select
import shlex
import shutil
import struct
import subprocess
import sys
import termios
import time
import tty


_ALT_SCREEN_ON = b'\x1b[?1049h'
_OUTPUT_CAP = 50 * 1024   # max bytes kept per command for dashboard display
_ALT_SCREEN_OFF = b'\x1b[?1049l'
_PROMPT = b'__naush_p_a3f97c2e__'
_EXIT_RE = re.compile(rb'__naush_x_([0-9]+)_a3f97c2e__\r?\n?')
_CWD_RE  = re.compile(rb'__naush_wd_(.*?)_a3f97c2e__\r?\n?')

# All marker fragments we never want to leak into the streamed output.
# Order matters: longer first so .replace() strips the trailing newline too.
_HIDE_LITERALS: tuple[bytes, ...] = (
    _PROMPT + b'\r\n',
    _PROMPT + b'\n',
    _PROMPT,
)

# Possible *prefixes* of a marker that may appear at the tail of a chunk
# while the rest is still in flight.  We hold these back from live
# streaming until the next chunk completes (or rules out) the marker.
_PARTIAL_PREFIXES: tuple[bytes, ...] = (
    _PROMPT,
    _PROMPT + b'\n',
    b'__naush_x_',
)


def _strip_markers(data: bytes) -> bytes:
    for lit in _HIDE_LITERALS:
        data = data.replace(lit, b'')
    data = _EXIT_RE.sub(b'', data)
    return _CWD_RE.sub(b'', data)


def _safe_emit_end(buf: bytes) -> int:
    """Return the largest index ``p`` such that ``buf[:p]`` cannot be hiding
    the start of a marker still being assembled."""
    n = len(buf)
    longest = 0
    for marker in _PARTIAL_PREFIXES:
        cap = min(len(marker), n)
        for k in range(cap, 0, -1):
            if buf[n - k:n] == marker[:k]:
                if k > longest:
                    longest = k
                break
    return n - longest


def _decode(raw: bytes) -> str:
    return (
        raw.decode('utf-8', errors='replace')
        .replace('\r\n', '\n')
        .replace('\r', '')
    )


# --------------------------------------------------------------------------- #
# Persistent bash session                                                      #
# --------------------------------------------------------------------------- #

class _Bash:
    def __init__(self) -> None:
        self.master_fd, slave_fd = pty.openpty()

        try:
            cols, rows = shutil.get_terminal_size()
            fcntl.ioctl(
                slave_fd,
                termios.TIOCSWINSZ,
                struct.pack('HHHH', rows, cols, 0, 0),
            )
        except OSError:
            pass

        # Disable kernel echo and canonical line-buffering on the slave.
        # ICANON off matters for child programs (vim/nvim) that save the
        # tty mode at startup and restore it on exit: if ICANON were on,
        # terminal-reply bytes (which don't end in newline) would sit in
        # the canonical input buffer and the program would hang waiting
        # for replies that never reach its read().  Keep ISIG so Ctrl-C
        # still generates SIGINT for the foreground program.
        try:
            attrs = termios.tcgetattr(slave_fd)
            attrs[3] &= ~(termios.ECHO | termios.ICANON)  # type: ignore[index]
            termios.tcsetattr(slave_fd, termios.TCSANOW, attrs)
        except termios.error:
            pass

        bashrc = os.path.expanduser('~/.bashrc')
        if os.path.isfile(bashrc):
            argv = ['bash', '--noediting', '--rcfile', bashrc, '-i']
        else:
            argv = ['bash', '--noediting', '-i']

        def _preexec() -> None:
            try:
                fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)
            except OSError:
                pass

        self.proc = subprocess.Popen(
            argv,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            close_fds=True,
            start_new_session=True,
            preexec_fn=_preexec,
        )
        os.close(slave_fd)
        atexit.register(self.close)

        # Replace PS1/PS2 with sentinels and route the exit-code marker
        # through PROMPT_COMMAND so we never have to queue a follow-up
        # printf behind the user's command (which interactive programs
        # like vim/nvim would otherwise consume as keystrokes).  Also
        # re-assert -echo -icanon via stty in case bash reset the slave
        # tty when claiming its controlling terminal.  All on one line
        # so bash emits exactly one prompt at the end.
        init = (
            b"PS1='" + _PROMPT + b"\\n'; "
            b"PS2=''; "
            # Save $? before stty can overwrite it, then emit exit-code and cwd sentinels.
            b"PROMPT_COMMAND='_e=$?; stty -echo -icanon 2>/dev/null;"
            b" printf \"__naush_x_%d_a3f97c2e__\\n\" \"$_e\";"
            b" printf \"__naush_wd_%s_a3f97c2e__\\n\" \"$PWD\"'"
            b"\n"
        )
        os.write(self.master_fd, init)
        self._drain_to_prompt(timeout=10.0)

    # ----------------------------------------------------------------- helpers

    def _drain_to_prompt(self, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        buf = bytearray()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            try:
                r, _, _ = select.select(
                    [self.master_fd], [], [], min(0.2, remaining)
                )
            except (ValueError, OSError):
                return
            if not r:
                continue
            try:
                chunk = os.read(self.master_fd, 4096)
            except OSError:
                return
            if not chunk:
                return
            buf.extend(chunk)
            if _PROMPT in buf:
                return

    # --------------------------------------------------------------------- run

    def run(self, command: str) -> tuple[int, str]:
        # Send everything on a single shell input line.  PROMPT_COMMAND
        # emits the exit-code sentinel after the user's command ends, so
        # we never queue bytes behind an interactive program — anything
        # we wrote ahead would otherwise be read by vim/nvim/etc. as
        # keystrokes once they take over the slave PTY.
        cwd = os.getcwd()
        wrapped = (
            f'cd {shlex.quote(cwd)} 2>/dev/null; '.encode()
            + command.encode()
            + b'\n'
        )
        os.write(self.master_fd, wrapped)

        captured = bytearray()
        emitted_upto = 0
        output_buf = bytearray()   # bounded capture for dashboard display
        interactive = False        # program holds the screen via ESC[?1049h
        interactive_done = False   # program emitted ESC[?1049l; capture silently
        real_stdin_fd = sys.stdin.fileno()
        saved_term: list | None = None
        exit_code = 0

        # Put real stdin in raw mode for the whole command, not just for
        # interactive programs.  Otherwise terminal-query replies (kitty
        # XTVERSION, OSC 11 background-color, DA, …) that nvim/yazi/etc.
        # ask for during startup get echoed and line-buffered by the
        # kernel's cooked mode — the program then times out waiting for
        # an answer that's stuck in our stdin buffer.
        try:
            saved_term = termios.tcgetattr(real_stdin_fd)
            tty.setraw(real_stdin_fd)
        except termios.error:
            pass

        def _restore_term() -> None:
            nonlocal saved_term
            if saved_term is not None:
                try:
                    # TCSAFLUSH discards any unread bytes (late terminal
                    # replies, stray escape sequences) so they don't get
                    # echoed back to the user when we return to cooked mode.
                    termios.tcsetattr(
                        real_stdin_fd, termios.TCSAFLUSH, saved_term
                    )
                except termios.error:
                    pass
                saved_term = None

        try:
            while True:
                try:
                    r, _, _ = select.select(
                        [self.master_fd, real_stdin_fd], [], []
                    )
                except (ValueError, OSError):
                    break

                for fd in r:
                    try:
                        chunk = os.read(fd, 4096)
                    except OSError:
                        chunk = b''
                    if not chunk:
                        continue
                
                    # 1. Handle user input (Stdin -> Master PTY)
                    if fd != self.master_fd:
                        try:
                            os.write(self.master_fd, chunk)
                        except OSError:
                            pass
                        continue
                
                    # 2. Handle process output (Master PTY -> Stdout/Capture)
                    prev_len = len(captured)
                    captured.extend(chunk)
                
                    # STATE: Post-interactive (Silent capture until final sentinel)
                    if interactive_done:
                        sys.stdout.buffer.write(chunk)
                        sys.stdout.buffer.flush()
                
                    # STATE: Interactive passthrough (Inside alt-screen like vim/top)
                    elif interactive:
                        search_start = max(0, prev_len - (len(_ALT_SCREEN_OFF) - 1))
                        off_idx = captured.find(_ALT_SCREEN_OFF, search_start)
                
                        if off_idx < 0:
                            sys.stdout.buffer.write(chunk)
                        else:
                            # Write only up to the "Alt-Screen Off" sequence
                            chunk_off_end = off_idx + len(_ALT_SCREEN_OFF) - prev_len
                            if chunk_off_end > 0:
                                sys.stdout.buffer.write(chunk[:chunk_off_end])
                            interactive_done = True
                        sys.stdout.buffer.flush()
                
                    # STATE: Normal streaming (Check for alt-screen entry or completion)
                    else:
                        boundary = bytes(captured[max(0, prev_len - len(_ALT_SCREEN_ON)):])
                        if _ALT_SCREEN_ON in boundary:
                            interactive = True
                            # Flush any pre-chunk data not yet emitted, stripping markers.
                            # Don't include the new chunk here — the splice block below writes it.
                            pre_chunk = _strip_markers(bytes(captured[emitted_upto:prev_len]))
                            if pre_chunk:
                                sys.stdout.buffer.write(pre_chunk)

                            # Splice a terminal clear for a clean canvas
                            on_idx = chunk.find(_ALT_SCREEN_ON)
                            if on_idx >= 0:
                                on_end = on_idx + len(_ALT_SCREEN_ON)
                                sys.stdout.buffer.write(chunk[:on_end] + b'\x1b[2J\x1b[H' + chunk[on_end:])
                            else:
                                sys.stdout.buffer.write(chunk)
                            
                            sys.stdout.buffer.flush()
                            emitted_upto = len(captured)
                            continue # Skip standard exit check for this specific chunk
                
                    # 3. Universal Exit/Sentinel Check
                    em = _EXIT_RE.search(captured)
                    if em and captured.find(_PROMPT, em.end()) >= 0:
                        exit_code = int(em.group(1))

                        # Sync naush's cwd to wherever bash landed after the command.
                        cwd_m = _CWD_RE.search(captured, em.end())
                        if cwd_m:
                            new_cwd = cwd_m.group(1).decode('utf-8', errors='replace')
                            if new_cwd and new_cwd != os.getcwd():
                                try:
                                    os.chdir(new_cwd)
                                except OSError:
                                    pass

                        # If we weren't in interactive mode, flush the final bit of text
                        if not (interactive or interactive_done):
                            tail = _strip_markers(bytes(captured[emitted_upto:em.start()]))
                            if tail:
                                sys.stdout.buffer.write(tail)
                                sys.stdout.buffer.flush()
                                output_buf.extend(tail)
                        return exit_code, _decode(bytes(output_buf))
                
                    # 4. Standard Streaming Flush (only if not interactive)
                    if not (interactive or interactive_done):
                        safe_end = _safe_emit_end(bytes(captured))
                        if safe_end > emitted_upto:
                            flushed = _strip_markers(bytes(captured[emitted_upto:safe_end]))
                            if flushed:
                                sys.stdout.buffer.write(flushed)
                                sys.stdout.buffer.flush()
                                output_buf.extend(flushed)
                                if len(output_buf) > _OUTPUT_CAP:
                                    del output_buf[:len(output_buf) - _OUTPUT_CAP]
                            emitted_upto = safe_end
                            # Keep only the un-emitted tail to bound memory usage.
                            if emitted_upto > 8192:
                                captured = captured[emitted_upto:]
                                emitted_upto = 0

                if self.proc.poll() is not None:
                    break

        finally:
            _restore_term()

        if interactive:
            self._drain_to_prompt(timeout=2.0)
            return 0, ''

        # bash died unexpectedly — flush the remainder.
        tail = _strip_markers(bytes(captured[emitted_upto:]))
        if tail:
            sys.stdout.buffer.write(tail)
            sys.stdout.buffer.flush()
            output_buf.extend(tail)
        return exit_code, _decode(bytes(output_buf))

    def close(self) -> None:
        try:
            self.proc.terminate()
        except Exception:
            pass
        try:
            os.close(self.master_fd)
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# Public API                                                                   #
# --------------------------------------------------------------------------- #

_session: _Bash | None = None


def _bash() -> _Bash:
    global _session
    if _session is None or _session.proc.poll() is not None:
        _session = _Bash()
    return _session


def run_command(command: str) -> tuple[int, str]:
    """Execute *command*, returning ``(exit_code, captured_output)``."""
    command = command.strip()
    if not command:
        return 0, ''

    head, args = _split_head(command)

    if head == 'cd':
        return _cd(args), ''
    if head == 'export':
        return _export(args), ''
    if head == 'unset':
        return _unset(args), ''
    if head == 'clear':
        return 0, ''
    if head in ('exit', 'logout', 'quit'):
        raise SystemExit(0)

    return _bash().run(command)


# --------------------------------------------------------------------------- #
# In-process builtins                                                          #
# --------------------------------------------------------------------------- #

def _split_head(command: str) -> tuple[str, list[str]]:
    try:
        tokens = shlex.split(command)
    except ValueError:
        return '', []
    return (tokens[0], tokens[1:]) if tokens else ('', [])


def _cd(args: list[str]) -> int:
    target = os.path.expanduser(args[0]) if args else os.path.expanduser('~')
    try:
        os.chdir(target)
        return 0
    except OSError as exc:
        print(f'cd: {exc}', file=sys.stderr)
        return 1


def _export(args: list[str]) -> int:
    for arg in args:
        if '=' in arg:
            k, _, v = arg.partition('=')
            if k:
                os.environ[k] = v
    return 0


def _unset(args: list[str]) -> int:
    for name in args:
        os.environ.pop(name, None)
    return 0
