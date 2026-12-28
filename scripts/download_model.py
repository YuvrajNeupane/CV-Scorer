"""Download the meaning-match model once, into the models folder.

    python scripts/download_model.py

This is the only step that contacts Hugging Face. The server itself only ever
opens the copy saved here.
"""

import os
import sys
from pathlib import Path

os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_VERBOSITY"] = "error"  # hides advice about signing in
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from huggingface_hub import snapshot_download  # noqa: E402

from server import config  # noqa: E402


def main() -> None:
    print(f"Downloading {config.MODEL_NAME} (about 91 MB) to {config.MODEL_PATH}")
    snapshot_download(
        config.MODEL_NAME,
        revision=config.MODEL_REVISION,
        local_dir=config.MODEL_PATH,
        allow_patterns=["*.json", "vocab.txt", "model.safetensors", "README.md"],
        ignore_patterns=["onnx/*", "openvino/*", "data_config.json", "train_script.py"],
    )
    print("Done.")


if __name__ == "__main__":
    main()
