"""Read a job description from a link that the user gave.

This is the only part of CV Scorer that opens a website. It loads that one page
and nothing else, and it never has the CV, so it cannot send it anywhere.

The server runs inside the user's own network, so a link could point to a
router, a printer or CV Scorer itself. Only addresses on the public internet are
opened. The address is looked up once, checked, and then used for the
connection, so that a website cannot pass the check and then change it.
"""

import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import zlib
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from queue import Empty, Queue
from threading import Thread
from urllib.parse import quote, urljoin, urlsplit

import truststore

from server import config

MOST_SECONDS = 10  # for everything, including redirects
MOST_BYTES = 2 * 1024 * 1024
MOST_REDIRECTS = 3
MOST_ADDRESSES = 4  # to try, if a website has several
PORTS = {"http": 80, "https": 443}

MOST_TITLE_CHARACTERS = 80
FEWEST_WORDS = 60  # a job description is longer than a login or cookie page
FEWEST_SIGNS = 3

PASTE = "Paste the job description instead."

_HEADERS = {
    "User-Agent": "CV-Scorer/1.0",
    "Accept": "text/html, text/plain;q=0.9",
    "Accept-Language": "en-GB, en;q=0.8",
    "Accept-Encoding": "gzip",
    "Connection": "close",
}


@dataclass
class Job:
    title: str
    text: str


class LinkError(Exception):
    """The link cannot be used. The message is safe to show to the user."""


def read_job_link(url: str) -> Job:
    """Load one page and return the job description in it."""
    kind, page = _load(url.strip())
    job = Job("", page) if kind == "text/plain" else _find_job(page)
    if not _looks_like_job(job.text):
        raise LinkError(f"No job description was found on this page. It may need a login. {PASTE}")
    return Job(job.title[:200], job.text[: config.MAX_SCORE_CHARACTERS - 300])


# --- Loading the page ------------------------------------------------------


def _load(url: str) -> tuple[str, str]:
    """Return the kind of page and its text, following a few redirects."""
    deadline = time.monotonic() + MOST_SECONDS
    try:
        for _ in range(MOST_REDIRECTS + 1):
            response, connection = _open(url, deadline)
            try:
                if response.status in (301, 302, 303, 307, 308):
                    # The new address goes through every check again.
                    url = urljoin(url, response.getheader("Location", ""))
                    continue
                return _read(response, deadline)
            finally:
                connection.close()
    except TimeoutError:
        raise LinkError(f"This page took too long to load. {PASTE}") from None
    except (OSError, http.client.HTTPException, zlib.error, ValueError):
        raise LinkError(f"This page could not be opened. {PASTE}") from None
    raise LinkError(f"This link leads from page to page too many times. {PASTE}")


def _open(url: str, deadline: float) -> tuple[http.client.HTTPResponse, http.client.HTTPConnection]:
    parts = urlsplit(url)
    if parts.scheme not in PORTS or not parts.hostname:
        raise LinkError("Use a link that starts with https:// or http://.")
    if parts.username is not None or parts.password is not None:
        raise LinkError(f"Links that hold a user name or password are not opened. {PASTE}")
    port = parts.port or PORTS[parts.scheme]
    if port not in PORTS.values():
        raise LinkError(f"This link uses an unusual port, so it was not opened. {PASTE}")

    host = parts.hostname.encode("idna").decode("ascii") if not parts.hostname.isascii() else parts.hostname
    sock = _connect(_public_addresses(host, port, deadline), port, deadline)
    try:
        if parts.scheme == "https":
            sock = _secure(sock, host, deadline)
        connection = http.client.HTTPConnection(host, port)
        connection.sock = sock  # it never looks up the address again
        path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._")
        query = f"?{quote(parts.query, safe='/%:@!$&()*+,;=~-._?')}" if parts.query else ""
        name = f"[{host}]" if ":" in host else host
        address = name if port == PORTS[parts.scheme] else f"{name}:{port}"
        connection.request("GET", path + query, headers={"Host": address, **_HEADERS})
        return connection.getresponse(), connection
    except BaseException:
        sock.close()
        raise


def _public_addresses(host: str, port: int, deadline: float) -> list[str]:
    """Look up a website, and refuse it if any of its addresses is not public."""
    answers: Queue = Queue()

    def look_up() -> None:
        try:
            answers.put(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except (OSError, UnicodeError) as error:
            answers.put(error)

    # Windows can take a long time to give up, so do not wait for it.
    Thread(target=look_up, daemon=True).start()
    try:
        found = answers.get(timeout=_left(deadline))
    except Empty:
        raise TimeoutError from None
    if isinstance(found, Exception):
        raise LinkError(f"This website was not found. Check the link. {PASTE}")
    addresses = list(dict.fromkeys(entry[4][0] for entry in found))
    if not addresses or not all(map(_is_public, addresses)):
        raise LinkError(f"This link does not lead to a public website, so it was not opened. {PASTE}")
    return addresses[:MOST_ADDRESSES]


_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if ip.version == 6:
        # Some IPv6 addresses only wrap an IPv4 address.
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo and ip.teredo[1])
        if ip in _NAT64:
            inner = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        if inner:
            return _is_public(str(inner))
        if ip.is_site_local:
            return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified)


def _left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError
    return left


class _Socket(socket.socket):
    """A socket that _stop_on_time() can change."""


def _stop_on_time(sock: socket.socket, deadline: float) -> None:
    """Make a slow website, which sends one byte at a time, stop on time too."""
    read = sock.recv_into

    def recv_into(*arguments, **options):
        sock.settimeout(_left(deadline))
        return read(*arguments, **options)

    sock.recv_into = recv_into


def _connect(addresses: list[str], port: int, deadline: float) -> socket.socket:
    problem: OSError = OSError()
    for address in addresses:
        family = socket.AF_INET6 if ":" in address else socket.AF_INET
        sock = _Socket(family, socket.SOCK_STREAM)
        try:
            sock.settimeout(_left(deadline))
            sock.connect((address, port))
            _stop_on_time(sock, deadline)
            return sock
        except OSError as error:
            sock.close()
            problem = error
    raise problem


def _secure_context() -> truststore.SSLContext:
    # Windows checks the certificate, as it does for Chrome. Python alone does
    # not know every website, because Windows adds roots only when they are used.
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _secure(sock: socket.socket, host: str, deadline: float) -> ssl.SSLSocket:
    sock.settimeout(_left(deadline))
    secure = _secure_context().wrap_socket(sock, server_hostname=host)
    _stop_on_time(secure, deadline)
    return secure


def _read(response: http.client.HTTPResponse, deadline: float) -> tuple[str, str]:
    if response.status in (401, 402, 403, 407, 429, 451, 503, 999):
        raise LinkError(f"This website does not let other programs read the page. {PASTE}")
    if response.status in (404, 410):
        raise LinkError(f"This page does not exist any more. Check the link. {PASTE}")
    if response.status != 200:
        raise LinkError(f"This page could not be opened. {PASTE}")
    kind = response.headers.get_content_type()
    if kind not in ("text/html", "application/xhtml+xml", "text/plain"):
        raise LinkError(f"This link is not a web page. {PASTE}")
    encoding = response.getheader("Content-Encoding", "identity").strip().lower()
    if encoding not in ("identity", "gzip", ""):
        raise LinkError(f"This page could not be read. {PASTE}")

    # A small download can unpack to a huge page, so count what comes out.
    unpack = zlib.decompressobj(wbits=31) if encoding == "gzip" else None
    data = bytearray()
    received = 0
    while chunk := response.read1(65536):
        _left(deadline)
        received += len(chunk)
        data += unpack.decompress(chunk, MOST_BYTES + 1 - len(data)) if unpack else chunk
        if max(len(data), received) > MOST_BYTES:
            raise LinkError(f"This page is too large. {PASTE}")
    return kind, _decode(bytes(data), response.headers.get_content_charset())


def _decode(data: bytes, charset: str | None) -> str:
    if not charset:
        named = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:2048], re.I)
        charset = named[1].decode("ascii") if named else "utf-8"
    try:
        return data.decode(charset, "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


# --- Finding the job in the page -------------------------------------------

_SKIP = {"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside",
         "form", "button", "select", "iframe", "head", "dialog"}  # fmt: skip
_BLOCKS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th",
           "section", "article", "main", "dt", "dd", "table", "blockquote", "hr"}  # fmt: skip


class _Page(HTMLParser):
    """Collects the visible text of a page, its headings and its job data."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.everything: list[str] = []
        self.main: list[str] = []
        self.headings: list[str] = []
        self.name: list[str] = []
        self.data: list[str] = []
        self._skipping: list[str] = []
        self._in_main = 0
        self._inside = ""  # "h1", "title" or "data"

    def handle_starttag(self, tag, attributes):
        if tag == "script" and "ld+json" in (dict(attributes).get("type") or ""):
            self._inside = "data"
            self.data.append("")
        elif tag == "title" and not self.name:
            self._inside = "title"
        elif tag == "h1":
            self._inside = "h1"
            self.headings.append("")
        if tag in _SKIP:
            self._skipping.append(tag)
        if tag in ("main", "article"):
            self._in_main += 1
        if tag in _BLOCKS:
            self._write("\n• " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in ("script", "title", "h1"):
            self._inside = ""
        if tag in self._skipping:
            # Pages often forget to close a tag, so close everything inside it.
            while self._skipping.pop() != tag:
                pass
        if tag in ("main", "article"):
            self._in_main = max(0, self._in_main - 1)
        if tag in _BLOCKS and tag != "br":
            self._write("\n")

    def handle_data(self, data):
        if self._inside == "data":
            self.data[-1] += data
        elif self._inside == "title":
            self.name.append(data)
        elif self._inside == "h1":
            self.headings[-1] += data
        self._write(re.sub(r"\s+", " ", data))

    def _write(self, text: str) -> None:
        if not self._skipping:
            self.everything.append(text)
            if self._in_main:
                self.main.append(text)


def _parse(html: str) -> _Page:
    page = _Page()
    page.feed(html)
    page.close()
    return page


def _tidy(pieces: list[str]) -> str:
    lines = (" ".join(line.split()) for line in "".join(pieces).split("\n"))
    return "\n".join(line for line in lines if line not in ("", "•"))


def _find_job(html: str) -> Job:
    page = _parse(html)
    # Many job sites describe the job in a standard form for search engines.
    for block in page.data:
        for item in _items(block):
            text = _tidy(_parse(unescape(str(item.get("description", "")))).everything)
            if len(text.split()) >= FEWEST_WORDS:
                return Job(_line(str(item.get("title", ""))), text)
    main = _tidy(page.main)
    text = main if _looks_like_job(main) else _tidy(page.everything)
    return Job(_find_title(page), text)


def _find_title(page: _Page) -> str:
    """Use the main heading, or the page's name if the heading is about something else."""
    name = re.split(r"\s[|–—-]\s", _line(" ".join(page.name)))[0]
    headings = [line for heading in page.headings if (line := _line(heading))]
    words = set(re.findall(r"\w+", name.lower()))
    for heading in headings:
        shared = words & set(re.findall(r"\w+", heading.lower()))
        if shared and len(shared) >= len(words) / 3:
            # A long heading also holds details, such as the place.
            return heading if len(heading) <= MOST_TITLE_CHARACTERS else name
    return headings[0] if headings else name


def _items(block: str) -> list[dict]:
    """Return each JobPosting in a block of JSON-LD."""
    try:
        waiting = [json.loads(block)]
    except (ValueError, RecursionError):
        return []
    jobs = []
    while waiting:
        item = waiting.pop(0)
        if isinstance(item, list):
            waiting += item
        elif isinstance(item, dict):
            kinds = item.get("@type")
            if "JobPosting" in (kinds if isinstance(kinds, list) else [kinds]):
                jobs.append(item)
            waiting.append(item.get("@graph"))
    return jobs


def _line(text: str) -> str:
    return " ".join(unescape(text).split())


_SIGNS = [
    r"responsibilit|duties|you will|you'll|you’ll",
    r"requirement|essential|qualification|must have",
    r"\bexperience\b",
    r"\bskills?\b",
    r"\bsalary\b|£\s?\d|per (?:hour|annum|year)",
    r"full[- ]time|part[- ]time|permanent|contract|\bhours\b",
    r"\bthe role\b|this role|about you|we are looking|we're looking|we’re looking",
    r"\bapply\b|closing date|vacancy",
]


def _looks_like_job(text: str) -> bool:
    if len(text.split()) < FEWEST_WORDS:
        return False
    return sum(bool(re.search(sign, text, re.I)) for sign in _SIGNS) >= FEWEST_SIGNS
