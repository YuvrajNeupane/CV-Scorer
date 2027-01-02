"""Settings for the local server."""

from pathlib import Path

# Keep this on the loopback address so other computers can never connect.
HOST = "127.0.0.1"
PORT = 8765

# Word only opens add-ins from a secure address, so it has a second one. The
# certificate is made by scripts/setup_word.py. Without it, Word is left out.
WORD_PORT = 8766
CERTIFICATE_PATH = Path.home() / ".office-addin-dev-certs" / "localhost.crt"
CERTIFICATE_KEY_PATH = CERTIFICATE_PATH.with_suffix(".key")

# Host header values the server accepts. Anything else is refused, which stops
# a website from reaching the server through a domain name it controls.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

# Websites and extensions whose requests are accepted. Browsers name the sender
# in the Origin header. The extension's ID comes from the key in its manifest.
EXTENSION_ID = "mcdcchndohpjobcikhahidakgogdgogp"
ALLOWED_ORIGINS = [
    *(f"http://{host}:{PORT}" for host in ALLOWED_HOSTS),
    f"chrome-extension://{EXTENSION_ID}",
    f"https://localhost:{WORD_PORT}",
]

# Raise this here and in panel-src/src/server.ts when the panel needs something
# new from the server. A server that was left open during an update then gives a
# clear message instead of answers that the panel cannot read.
VERSION = "9"

# The web page where a CV can be uploaded and scored.
PANEL_PATH = Path(__file__).resolve().parent.parent / "panel"
WORD_PATH = PANEL_PATH.parent / "word-addin"

# The scores that were checked, without the CV or the job description. It opens in Excel.
HISTORY_PATH = PANEL_PATH.parent / "history" / "scores.csv"

# The longest name of a CV, a role or a job to save.
MAX_NAME_CHARACTERS = 200

# The most checks that /history returns, newest last.
MAX_HISTORY = 500

# The same score again within this time is the same check.
SAME_CHECK_MINUTES = 30

# The largest file that can be sent to /extract.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

# The most text that can be sent to /detect or /score.
MAX_TEXT_BYTES = 1024 * 1024

# The largest web page that the extension can send to /job-page.
MAX_PAGE_BYTES = 2 * 1024 * 1024

# The longest CV or job description to score, about 20 pages.
MAX_SCORE_CHARACTERS = 60_000

# The longest link to a job description.
MAX_LINK_CHARACTERS = 2_000

# The longest bullet to rewrite.
MAX_BULLET_CHARACTERS = 1_000

# The most bullets to offer other verbs for.
MAX_BULLETS = 300

# A document is a CV if it has at least this many points and standard headings.
# At 6 points, some job adverts and company profiles were accepted too.
CV_MIN_POINTS = 7
CV_MIN_HEADINGS = 2

# The model that compares meaning, saved by scripts/download_model.py. The
# revision is fixed so that everyone gets the same model and the same scores.
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "all-MiniLM-L6-v2"

# How much each part counts towards the total out of 100. A part that is not
# available is left out, and the others are scaled up to fill its place.
WEIGHTS = {"job_match": 50, "writing": 25, "ats_format": 15, "grammar": 10}

# How much following the custom of a chosen country counts, next to the weights
# above. Without a country, this part is left out.
COUNTRY_WEIGHT = 15

# Within the job match: skills found, and similarity of meaning.
SKILLS_SHARE = 35
MEANING_SHARE = 15

# The grammar checker and its own copy of Java, saved in the tools folder by
# scripts/download_languagetool.py.
TOOLS_PATH = Path(__file__).resolve().parent.parent / "tools"
LANGUAGETOOL_PATH = TOOLS_PATH / "LanguageTool-6.6"
JAVA_PATH = TOOLS_PATH / "java" / "bin" / "java.exe"

# The program and language model that suggest rewrites, saved in the tools
# folder by scripts/download_ollama.py. A smaller model, such as "qwen3:1.7b",
# is faster but gives weaker suggestions.
OLLAMA_PATH = TOOLS_PATH / "ollama"
OLLAMA_DATA_PATH = TOOLS_PATH / "ollama-data"
REWRITE_MODEL = "qwen3:4b"
