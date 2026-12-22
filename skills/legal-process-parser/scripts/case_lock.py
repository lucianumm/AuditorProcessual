"""One writer per case directory.

Ingestion rebuilds the memory from what it read at the start, so two of them at once lose documents.
The lock belongs to the operating system (flock on POSIX, byte lock on Windows): it ends with the
process that holds it, even if killed, so there is no stale lock to judge by age or PID.
"""
from __future__ import annotations

import contextlib
import functools
import json
import os
import sys
import threading
import time
import types
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any, Callable, Iterator, TypeVar

F = TypeVar("F", bound=Callable[..., Any])

LOCK_NAME = ".caso.lock"
WAIT_ENV = "AUDITOR_PROCESSUAL_LOCK_WAIT"
DEFAULT_WAIT_SECONDS = 120.0
_LOCKED_BYTE = 4096  # beyond the holder note, which others must be able to read on Windows

# The scripts are imported both as "scripts.x" and as "x"; two copies of this module must share what the process holds.
_state = sys.modules.setdefault("_auditor_processual_case_lock", types.ModuleType("_auditor_processual_case_lock"))
_guard: Any = _state.__dict__.setdefault("guard", threading.Lock())
_held: dict[str, Any] = _state.__dict__.setdefault("held", {})


class CaseBusy(ValueError):
    """Another process is writing to this case."""


def _try_lock(handle: IO[bytes]) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(_LOCKED_BYTE)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)  # type: ignore[attr-defined]
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(handle: IO[bytes]) -> None:
    if os.name == "nt":
        import msvcrt
        handle.seek(_LOCKED_BYTE)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)  # type: ignore[attr-defined]
    else:
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _holder(path: Path) -> str:
    try:
        note = json.loads(path.read_bytes().split(b"\0")[0].decode("utf-8"))
        return f"processo {note['pid']}, {note['purpose']}, desde {note['since']}"
    except (OSError, ValueError, KeyError):
        return "outro processo"


@contextlib.contextmanager
def case_lock(output: Path, purpose: str, *, wait: float | None = None) -> Iterator[None]:
    """Hold the case for writing; nested calls of the same thread pass straight through."""
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    if wait is None:
        try:
            wait = max(0.0, float(os.environ.get(WAIT_ENV, DEFAULT_WAIT_SECONDS)))
        except ValueError:
            wait = DEFAULT_WAIT_SECONDS
    with _guard:
        lock, depth = _held.setdefault(os.path.normcase(str(output)), (threading.RLock(), [0]))
    deadline = time.monotonic() + wait
    path = output / LOCK_NAME
    busy = f"Caso em uso por {{holder}}; esperei {wait:.0f} s. Nada foi gravado por este comando: rodar de novo quando o outro terminar ({WAIT_ENV} muda a espera)."
    if not lock.acquire(timeout=wait):
        raise CaseBusy(busy.format(holder="outra tarefa deste processo"))
    try:
        if depth[0]:
            depth[0] += 1
            try:
                yield
            finally:
                depth[0] -= 1
            return
        with open(path, "a+b") as handle:
            while not _try_lock(handle):
                if time.monotonic() >= deadline:
                    raise CaseBusy(busy.format(holder=_holder(path)))
                time.sleep(0.1)
            depth[0] = 1
            try:
                handle.truncate(0)
                note = {"pid": os.getpid(), "purpose": purpose, "since": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
                handle.write(json.dumps(note, ensure_ascii=False).encode("utf-8"))
                handle.flush()
                yield
            finally:
                depth[0] = 0
                _unlock(handle)
    finally:
        lock.release()


def locked(purpose: str) -> Callable[[F], F]:
    """Hold the case (first parameter, `output`) while the function reads, changes and writes it."""
    def wrap(function: F) -> F:
        @functools.wraps(function)
        def inner(output: Path, *args: Any, **kwargs: Any) -> Any:
            with case_lock(output, purpose):
                return function(output, *args, **kwargs)
        return inner  # type: ignore[return-value]
    return wrap
