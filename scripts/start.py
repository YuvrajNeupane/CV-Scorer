"""Start the server and open the panel in the browser. Run by start.cmd."""

import json
import socket
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import config  # noqa: E402

PANEL = f"http://{config.HOST}:{config.PORT}"
START_SECONDS = 180  # the first start after setup can be slow


def running_version() -> str | None:
    """Return the version of the CV Scorer that is running, or None if none is."""
    try:
        with urllib.request.urlopen(f"{PANEL}/health", timeout=5) as response:
            answer = json.load(response)
            return answer.get("version", "1") if answer["server"] == "running" else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_port_taken() -> bool:
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex((config.HOST, config.PORT)) == 0


def open_when_ready() -> None:
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline:
        if running_version():
            webbrowser.open(PANEL)
            print(f"\nCV Scorer is running at {PANEL}")
            print("Keep this window open while you use it. Close it to stop CV Scorer.", flush=True)
            return
        time.sleep(0.5)


def main() -> None:
    version = running_version()
    if version and version != config.VERSION:
        raise SystemExit(
            "CV Scorer was updated, but the old version is still running. Close its window, "
            "which is also called CV Scorer, then open start.cmd again."
        )
    if version:
        print("CV Scorer is already running.")
        webbrowser.open(PANEL)
        return
    if is_port_taken():
        raise SystemExit(
            f"Another program is using port {config.PORT}, which CV Scorer needs. Close that "
            "program or restart your computer, then open start.cmd again."
        )

    print("Starting CV Scorer. This can take a minute.", flush=True)
    Thread(target=open_when_ready, daemon=True).start()
    try:
        from server.main import main as serve
    except ImportError as error:
        raise SystemExit(f"Part of CV Scorer is missing ({error.name}). Open setup.cmd again.") from None
    serve(log_level="warning")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
