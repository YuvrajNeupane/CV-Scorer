"""Settings for the local server."""

# Keep this on the loopback address so other computers can never connect.
HOST = "127.0.0.1"
PORT = 8765

# Host header values the server accepts. Anything else is refused, which stops
# a website from reaching the server through a domain name it controls.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
