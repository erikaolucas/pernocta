"""`pernocta export likec4 --serve` (cli.md §5.11): LikeC4's own dev server on the export,
which is written again whenever the model changes. LikeC4 reloads what changed, so the
picture follows the model. pernocta draws nothing itself (ADR 0027)."""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import threading
from collections.abc import Callable
from typing import Any

from pernocta.api.errors import PernoctaError
from pernocta.api.session import Session
from pernocta.operations.export_likec4 import likec4, work

ENV = "PERNOCTA_LIKEC4"  # the command that runs LikeC4, if not `likec4` or npx


class NoLikeC4(Exception):
    pass


def likec4_command() -> list[str]:
    """How to run LikeC4: `$PERNOCTA_LIKEC4`, else `likec4` on the PATH, else npx with the
    version the export is written for."""
    if named := os.environ.get(ENV):
        return shlex.split(named)
    if found := shutil.which("likec4"):
        return [found]
    if npx := shutil.which("npx"):
        return [npx, "--yes", f"likec4@{likec4.VERSION}"]
    raise NoLikeC4(
        f"LikeC4 needs Node.js: install it (npx then fetches likec4@{likec4.VERSION}), "
        f"or install LikeC4 and put it on the PATH, or name its command in {ENV}"
    )


def serve(
    session: Session,
    first: work.ExportResult,
    view: str | None,
    port: int | None,
    write: Callable[[work.ExportResult], None],
    warn: Callable[[str], None],
    stop: threading.Event | None = None,
) -> int:
    """Run LikeC4's server on `first.out` and export again on every change, until the
    server exits or `stop` is set. Returns the server's exit code, or 0 if stopped."""
    command = [*likec4_command(), "start", str(first.out)]
    if port is not None:
        command += ["--port", str(port)]
    # Its own process group, so that stopping it stops what npx started too.
    process = subprocess.Popen(command, start_new_session=os.name == "posix")
    stop = stop or threading.Event()
    exited = threading.Event()

    def wait() -> None:
        process.wait()
        exited.set()
        stop.set()

    threading.Thread(target=wait, daemon=True).start()
    # Ctrl-C reaches only pernocta, the server being in its own group; a terminal closed or
    # a `kill` must not leave the server running either.
    previous = _trap(stop)
    try:
        for _ in session.watch(stop):
            try:
                write(work.export(session, view, first.out))
            except PernoctaError as error:
                warn(f"not exported: {error}")  # the model may be mid-edit; keep serving
    except KeyboardInterrupt:
        pass
    finally:
        _restore(previous)
        # Decided before stopping it: once stopped, the server has exited too.
        by_itself = exited.is_set()
        if not by_itself:
            _end(process)
    return process.returncode if by_itself else 0


type _Handlers = dict[int, Any]


def _trap(stop: threading.Event) -> _Handlers:
    """Set `stop` on SIGTERM and SIGHUP; returns the handlers they had. Only the main thread
    can handle signals, so elsewhere nothing changes."""
    if threading.current_thread() is not threading.main_thread():
        return {}

    def handle(number: int, frame: object) -> None:
        del number, frame
        stop.set()

    found: _Handlers = {}
    for name in ("SIGTERM", "SIGHUP"):
        number: int | None = getattr(signal, name, None)
        if number is not None:
            found[number] = signal.signal(number, handle)
    return found


def _restore(handlers: _Handlers) -> None:
    for number, handler in handlers.items():
        signal.signal(number, handler)


def _end(process: subprocess.Popen[bytes]) -> None:
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        process.wait(timeout=5)
    except ProcessLookupError:
        pass
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait()
