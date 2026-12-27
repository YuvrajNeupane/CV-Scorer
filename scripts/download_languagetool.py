"""Download the grammar checker, and a copy of Java for it, into the tools folder.

    python scripts/download_languagetool.py

Nothing is installed on the computer, and any Java that is already installed
stays as it is. For now this works on 64-bit Windows only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from packages import check_computer, install  # noqa: E402

from server import config  # noqa: E402

# The checksums make sure that everyone gets exactly the same files.
LANGUAGETOOL_URL = "https://languagetool.org/download/LanguageTool-6.6.zip"
LANGUAGETOOL_SHA256 = "53600506b399bb5ffe1e4c8dec794fd378212f14aaf38ccef9b6f89314d11631"
JAVA_URL = (
    "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/"
    "OpenJDK21U-jre_x64_windows_hotspot_21.0.13.1_2.zip"
)
JAVA_SHA256 = "e15ee1e54a5a3b38027a09cedfa87bc3348d7dd3ce50866dd3d9671d7fffc6c1"


def main() -> None:
    check_computer()
    config.TOOLS_PATH.mkdir(exist_ok=True)
    install("LanguageTool (252 MB)", LANGUAGETOOL_URL, LANGUAGETOOL_SHA256, config.LANGUAGETOOL_PATH)
    install("Java (49 MB)", JAVA_URL, JAVA_SHA256, config.JAVA_PATH.parent.parent)
    print("Done.")


if __name__ == "__main__":
    main()
