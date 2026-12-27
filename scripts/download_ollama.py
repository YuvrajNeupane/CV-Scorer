"""Download Ollama and the language model that suggests rewrites.

    python scripts/download_ollama.py

Both go into the tools folder. Nothing is installed on the computer. For now
this works on 64-bit Windows only.
"""

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from packages import check_computer, install  # noqa: E402

from server import config  # noqa: E402
from server.rewrite import ollama  # noqa: E402

OLLAMA_URL = (
    "https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-amd64.zip"
)
OLLAMA_SHA256 = "29af00634c3e9122d0c48bc4973b96b5a1fd62ce359b0a25043c36c522bfc891"


def main() -> None:
    check_computer()
    config.TOOLS_PATH.mkdir(exist_ok=True)
    install("Ollama (1.7 GB)", OLLAMA_URL, OLLAMA_SHA256, config.OLLAMA_PATH)
    config.OLLAMA_DATA_PATH.mkdir(exist_ok=True)

    port = ollama.start()
    if port is None:
        raise SystemExit("Ollama did not start. Please try again.")
    try:
        download_model(port, config.REWRITE_MODEL)
    finally:
        ollama.stop()
    print("Done.")


def download_model(port: int, name: str) -> None:
    print(f"Downloading the model {name}")
    request = json.dumps({"model": name}).encode()
    shown = -1
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/pull", request) as response:
        for line in response:
            progress = json.loads(line)
            if "error" in progress:
                raise SystemExit(f"The model did not download: {progress['error']}")
            tenth = 10 * progress.get("completed", 0) // max(1, progress.get("total", 1))
            if progress.get("total", 0) > 100_000_000 and tenth != shown:
                shown = tenth
                print(f"  {tenth * 10}%", flush=True)


if __name__ == "__main__":
    main()
