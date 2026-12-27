"""Run a helper program on a free port that only this computer can reach.

The program starts when first needed and closes when Python does. Whatever it
prints is thrown away, so that it can never write CV text to a log.
"""

import atexit
import ctypes
import json
import logging
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

logger = logging.getLogger(__name__)

# Never send a CV through a proxy, whatever the computer's settings say.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ask(port: int, path: str, data: bytes | None, seconds: float) -> dict:
    """Send a request to a helper program and return its JSON answer."""
    # Not "localhost", because Windows then loses two seconds trying IPv6 first.
    url = f"http://127.0.0.1:{port}{path}"
    with _opener.open(url, data, timeout=max(1, seconds)) as response:
        return json.load(response)


@dataclass
class Command:
    arguments: list[str]
    folder: Path
    environment: dict[str, str] | None = None


class Program:
    def __init__(
        self,
        name: str,
        is_installed: Callable[[], bool],
        command: Callable[[int], Command],
        is_ready: Callable[[int, float], object],
        start_seconds: int,
    ):
        """Describe a program.

        `is_ready` is called with the port and the seconds left. It raises an
        OSError or ValueError for as long as the program cannot answer.
        """
        self.name = name
        self.is_installed = is_installed
        self._command = command
        self._is_ready = is_ready
        self._start_seconds = start_seconds
        self._process: subprocess.Popen | None = None
        self._job = None
        self._port: int | None = None
        self._starting = False
        self._lock = Lock()
        atexit.register(self.stop)

    def status(self) -> str:
        if not self.is_installed():
            return "not installed"
        if self._starting:
            return "starting"
        return "running" if self._is_running() else "not running"

    def _is_running(self) -> bool:
        return self._port is not None and self._process is not None and self._process.poll() is None

    def start(self) -> int | None:
        """Start the program if it is not running, and return its port."""
        with self._lock:
            if self._is_running():
                return self._port
            if not self.is_installed():
                return None
            self.stop()
            self._starting = True
            try:
                port = _free_port()
                command = self._command(port)
                self._process = subprocess.Popen(
                    command.arguments,
                    cwd=command.folder,
                    env=command.environment,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self._job = _close_with_python(self._process)
                if self._wait_until_ready(port):
                    self._port = port
                else:
                    self.stop()
                    logger.warning("%s did not start.", self.name)
            except OSError as error:
                logger.warning("%s did not start: %s", self.name, type(error).__name__)
            finally:
                self._starting = False
            return self._port

    def _wait_until_ready(self, port: int) -> bool:
        deadline = time.monotonic() + self._start_seconds
        while time.monotonic() < deadline and self._process.poll() is None:
            try:
                self._is_ready(port, deadline - time.monotonic())
                return True
            except (OSError, ValueError):
                time.sleep(0.25)
        return False

    def stop(self) -> None:
        self._port = None
        if self._job is not None:
            # This also ends any programs that this one started.
            _kernel().TerminateJobObject(self._job, 1)
            _kernel().CloseHandle(self._job)
            self._job = None
        if self._process is not None and self._process.poll() is None:
            self._process.kill()
        if self._process is not None:
            self._process.wait()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# --- Windows ---------------------------------------------------------------


class _Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [
        ("times", ctypes.c_int64 * 2),
        ("flags", ctypes.c_uint32),
        ("sizes", ctypes.c_size_t * 2),
        ("active", ctypes.c_uint32),
        ("affinity", ctypes.c_size_t),
        ("classes", ctypes.c_uint32 * 2),
        ("io", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    ]


_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMITS = 9


def _kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    return kernel


def _close_with_python(process: subprocess.Popen):
    """Ask Windows to end the program even if Python is closed suddenly.

    Returns the Windows job that the program now belongs to. Windows ends the
    program when the job is closed.
    """
    if sys.platform != "win32":
        return None
    kernel = _kernel()
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    limits = _Limits(flags=_KILL_ON_CLOSE)
    kernel.SetInformationJobObject(
        job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
    )
    kernel.AssignProcessToJobObject(job, ctypes.c_void_p(int(process._handle)))
    return job
