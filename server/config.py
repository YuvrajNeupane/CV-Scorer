"""Settings for the local server."""

# Keep this on the loopback address so other computers can never connect.
HOST = "127.0.0.1"
PORT = 8765

# Host header values the server accepts. Anything else is refused, which stops
# a website from reaching the server through a domain name it controls.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

# Websites and extensions whose requests are accepted. Browsers name the sender
# in the Origin header. This stays empty until the panel and add-ins exist.
ALLOWED_ORIGINS: list[str] = []

# The largest file that can be sent to /extract.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

# The longest text that can be sent to /detect.
MAX_TEXT_BYTES = 1024 * 1024

# A document is a CV if it has at least this many points and standard headings.
# At 6 points, some job adverts and company profiles were accepted too.
CV_MIN_POINTS = 7
CV_MIN_HEADINGS = 2
