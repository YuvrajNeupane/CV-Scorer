import gzip
import http.server
import json
import socket
import ssl
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest
import truststore
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from server import config, job_link
from server.job_link import LinkError, read_job_link, read_job_page
from server.main import app

ADVERT = (Path(__file__).parent / "fixtures" / "other" / "advert_analyst.txt").read_text(encoding="utf-8")
LINES = "".join(f"<p>{line}</p>" for line in ADVERT.splitlines())
PAGE = f"""<html><head><title>Analyst | Example Jobs</title><style>p {{}}</style></head><body>
<nav>Home Log in</nav><script>var hidden = "secret script";</script>
<main><h1>Data &amp; Insight Analyst</h1>{LINES}<ul><li>SQL</li></ul></main>
<footer>Cookies</footer></body></html>"""

PUBLIC = "93.184.216.34"
HTML = {"Content-Type": "text/html; charset=utf-8"}


@pytest.fixture
def web(monkeypatch):
    """A pretend internet: names lead to addresses, and pages are served from here."""
    state = SimpleNamespace(
        names={"jobs.example": [PUBLIC]}, pages={}, requests=[], connected=[], looked_up=[], slow=False
    )

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            length = int(self.headers.get("Content-Length") or 0)
            state.requests.append((self.path, dict(self.headers), self.rfile.read(length)))
            status, headers, body = state.pages.get(self.path, (404, HTML, ""))
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            body = body if isinstance(body, bytes) else body.encode()
            try:
                for piece in [body[i : i + 1] for i in range(len(body))] if state.slow else [body]:
                    self.wfile.write(piece)
                    if state.slow:
                        time.sleep(0.05)
            except OSError:
                pass  # the reader gave up, which some tests want

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    state.server = server
    Thread(target=server.serve_forever, args=[0.01], daemon=True).start()
    connect = job_link._connect

    def look_up(host, port, **options):
        state.looked_up.append(host)
        try:
            addresses = [str(job_link.ipaddress.ip_address(host))]
        except ValueError:
            addresses = state.names.get(host)
        if not addresses:
            raise socket.gaierror("unknown")
        return [(0, 0, 0, "", (address, port)) for address in addresses]

    def go(addresses, port, deadline):
        state.connected.append((addresses, port))
        return connect(["127.0.0.1"], server.server_port, deadline)

    monkeypatch.setattr(job_link.socket, "getaddrinfo", look_up)
    monkeypatch.setattr(job_link, "_connect", go)
    yield state
    server.shutdown()


def refused(url, message):
    with pytest.raises(LinkError, match=message) as error:
        read_job_link(url)
    return str(error.value)


# --- Reading a job ---------------------------------------------------------


def test_job_is_read_from_the_page(web):
    web.pages["/job/1?id=2"] = (200, HTML, PAGE)

    job = read_job_link(" http://jobs.example/job/1?id=2#top ")

    assert job.title == "Data & Insight Analyst"
    assert ADVERT.splitlines()[0] in job.text and "• SQL" in job.text
    for hidden in ("secret script", "Log in", "Cookies"):
        assert hidden not in job.text


@pytest.mark.parametrize(
    ("name", "headings", "title"),
    [
        ("Chef | Example Jobs", ["Chef"], "Chef"),
        ("Example Jobs", ["Chef de Partie"], "Chef de Partie"),
        ("Chef, Example Hotel | Jobs", ["17 jobs near you", "Chef"], "Chef"),
        ("Chef, Example Hotel | Jobs", ["17 jobs near you", f"Chef New Example Hotel {'Leeds ' * 12}"], "Chef, Example Hotel"),
        ("Chef - Example Jobs", [], "Chef"),
        ("", ["Chef"], "Chef"),
        ("", [], ""),
    ],
)
def test_title_of_the_job_is_found(web, name, headings, title):
    heads = "".join(f"<h1>\n <span>{heading}</span></h1>" for heading in headings)
    web.pages["/"] = (200, HTML, f"<title>{name}</title>{heads}<article>{LINES}</article>")

    assert read_job_link("http://jobs.example/").title == title


def test_job_data_for_search_engines_is_preferred(web):
    posting = {"@graph": [{"@type": "WebSite"}, {"@type": "JobPosting", "title": "Chef &amp; Baker", "description": LINES}]}
    page = f'<script type="application/ld+json">{json.dumps(posting)}</script><p>Accept cookies</p>'
    web.pages["/"] = (200, HTML, page)

    job = read_job_link("http://jobs.example")

    assert job.title == "Chef & Baker"
    assert "cookies" not in job.text and ADVERT.splitlines()[-1] in job.text


@pytest.mark.parametrize(
    "link",
    [
        "https://www.linkedin.com/jobs/search/?currentJobId=4504927945&keywords=data",
        "https://www.linkedin.com/jobs/collections/recommended/?currentJobId=4504927945",
        "https://ie.linkedin.com/jobs/view/senior-data-analyst-at-example-4504927945?trk=x",
        "https://www.linkedin.com/comm/jobs/view/4504927945/",
    ],
)
def test_link_from_a_linkedin_list_opens_the_job_itself(link):
    assert job_link._job_address(link) == "https://www.linkedin.com/jobs/view/4504927945/"


@pytest.mark.parametrize(
    "link",
    [
        "https://www.linkedin.com/jobs/search/?keywords=data",
        "https://www.linkedin.com/jobs/search/?currentJobId=../../x",
        "https://notlinkedin.com/jobs/view/4504927945",
        "https://jobs.example/?currentJobId=4504927945",
        "http://[bad",
        "linkedin.com/jobs/view/4504927945",
    ],
)
def test_other_links_stay_as_they_are(link):
    assert job_link._job_address(link) == link


def test_advert_is_taken_without_the_other_jobs_around_it(web):
    others = "<ul><li>Chef, apply now</li></ul>"
    advert = f'<div class="show-more-less-html__markup x"><div>Hello</div>{LINES}</div>'
    web.pages["/"] = (200, HTML, f"<main><h1>Analyst</h1><div>Sign in</div><div>{advert}</div>{others}</main>")

    text = read_job_link("http://jobs.example/").text

    assert text.startswith("Hello") and ADVERT.splitlines()[-1] in text
    assert "Chef" not in text and "Sign in" not in text


def test_packed_page_is_read(web):
    web.pages["/"] = (200, {**HTML, "Content-Encoding": "gzip"}, gzip.compress(PAGE.encode()))

    assert read_job_link("http://jobs.example/").title == "Data & Insight Analyst"


def test_redirect_to_another_public_page_is_followed(web):
    web.names["www.jobs.example"] = [PUBLIC]
    web.pages["/old"] = (302, {"Location": "http://www.jobs.example/new"}, "")
    web.pages["/new"] = (200, HTML, PAGE)

    assert read_job_link("http://jobs.example/old").title == "Data & Insight Analyst"
    assert [path for path, _, _ in web.requests] == ["/old", "/new"]


def test_only_the_one_page_is_loaded_and_nothing_is_sent(web):
    page = PAGE.replace("<main>", '<img src="/pixel.png"><script src="/track.js"></script><main>')
    web.pages["/job"] = (200, {**HTML, "Set-Cookie": "id=1"}, page)

    read_job_link("http://jobs.example/job")

    ((path, headers, body),) = web.requests
    assert (path, body) == ("/job", b"")
    assert set(headers) == {"Host", "User-Agent", "Accept", "Accept-Language", "Accept-Encoding", "Connection"}


# --- Addresses that are never opened ---------------------------------------

PRIVATE = [
    "127.0.0.1", "127.9.9.9", "0.0.0.0", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254",
    "100.64.0.1", "224.0.0.1", "255.255.255.255", "::1", "::", "fe80::1", "fc00::1", "fec0::1", "ff02::1",
    "::ffff:127.0.0.1", "::ffff:192.168.1.1", "64:ff9b::7f00:1", "64:ff9b::c0a8:101", "2002:7f00:1::",
]  # fmt: skip


@pytest.mark.parametrize("address", PRIVATE)
def test_private_addresses_are_refused(web, address):
    host = f"[{address}]" if ":" in address else address
    web.names["sneaky.example"] = [address]

    refused(f"http://{host}/", "does not lead to a public website")
    refused("http://sneaky.example/", "does not lead to a public website")
    assert web.connected == [] and web.requests == []


@pytest.mark.parametrize("address", [PUBLIC, "8.8.8.8", "2606:4700::1111", "64:ff9b::808:808"])
def test_public_addresses_are_allowed(address):
    assert job_link._is_public(address)


def test_one_private_address_among_public_ones_is_enough_to_refuse(web):
    web.names["mixed.example"] = [PUBLIC, "192.168.1.1"]

    refused("http://mixed.example/", "does not lead to a public website")
    assert web.connected == []


@pytest.mark.parametrize(
    "target",
    ["http://127.0.0.1:80/", "http://localhost/", "http://router.example/", "http://[::1]/", "//10.0.0.1/"],
)
def test_redirect_to_a_private_address_is_refused(web, target):
    web.names |= {"localhost": ["127.0.0.1"], "router.example": ["192.168.0.1"]}
    web.pages["/"] = (302, {"Location": target}, "")

    refused("http://jobs.example/", "does not lead to a public website")
    assert len(web.connected) == len(web.requests) == 1


def test_address_that_was_checked_is_the_one_that_is_used(web):
    """A website must not be able to change its address after the check."""
    web.pages["/"] = (200, HTML, PAGE)
    read_job_link("http://jobs.example/")

    assert web.looked_up == ["jobs.example"]
    assert web.connected == [([PUBLIC], 80)]


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("file:///C:/Windows/win.ini", "starts with https"),
        ("ftp://jobs.example/", "starts with https"),
        ("javascript:alert(1)", "starts with https"),
        ("jobs.example", "starts with https"),
        ("http://", "starts with https"),
        ("http://me:secret@jobs.example/", "user name or password"),
        ("http://jobs.example:8765/", "unusual port"),
        ("http://jobs.example:99999/", "could not be opened"),
        ("http://nowhere.example/", "not found"),
    ],
)
def test_other_links_are_refused(web, url, message):
    assert "secret" not in refused(url, message)
    assert web.connected == []


def test_redirect_to_a_file_is_refused(web):
    web.pages["/"] = (302, {"Location": "file:///C:/Windows/win.ini"}, "")

    refused("http://jobs.example/", "starts with https")


# --- Limits, and pages that cannot be used ---------------------------------


def test_endless_redirects_stop(web):
    web.pages["/"] = (302, {"Location": "/"}, "")

    refused("http://jobs.example/", "too many times")
    assert len(web.requests) == job_link.MOST_REDIRECTS + 1


@pytest.mark.parametrize("packed", [False, True])
def test_huge_page_is_refused(web, packed):
    body = b"a" * (job_link.MOST_BYTES * 3)
    headers = {**HTML, "Content-Encoding": "gzip"} if packed else HTML
    web.pages["/"] = (200, headers, gzip.compress(body) if packed else body)

    refused("http://jobs.example/", "too large")


def test_slow_page_stops_on_time(web, monkeypatch):
    monkeypatch.setattr(job_link, "MOST_SECONDS", 0.6)
    web.slow = True
    web.pages["/"] = (200, HTML, PAGE)

    started = time.monotonic()
    refused("http://jobs.example/", "too long")
    assert time.monotonic() - started < 2


def test_slow_name_look_up_stops_on_time(web, monkeypatch):
    monkeypatch.setattr(job_link, "MOST_SECONDS", 0.3)
    monkeypatch.setattr(job_link.socket, "getaddrinfo", lambda *args, **options: time.sleep(2))

    started = time.monotonic()
    refused("http://jobs.example/", "too long")
    assert time.monotonic() - started < 1.5


@pytest.mark.parametrize("status", [401, 403, 429, 451, 999])
def test_blocked_page_asks_for_the_text_and_is_not_tried_again(web, status):
    web.pages["/"] = (status, HTML, PAGE)

    assert "Open the link in Chrome" in refused("http://jobs.example/", "does not let other programs")
    assert len(web.requests) == 1


@pytest.mark.parametrize(
    ("headers", "body", "message"),
    [
        ({"Content-Type": "application/pdf"}, PAGE, "not a web page"),
        ({**HTML, "Content-Encoding": "br"}, PAGE, "could not be read"),
        ({**HTML, "Content-Encoding": "gzip"}, "not packed", "could not be opened"),
        (HTML, "<h1>Sign in</h1><form>Email Password</form>", "No job description"),
        (HTML, f"<p>{'We use cookies to improve your visit. ' * 30}</p>", "No job description"),
        (HTML, "", "No job description"),
    ],
)
def test_page_without_a_job_asks_for_the_text(web, headers, body, message):
    web.pages["/"] = (200, headers, body)

    said = refused("http://jobs.example/", message)
    assert ("Open the link in Chrome" if message == "No job description" else "Paste the job description") in said


@pytest.fixture
def secure_web(web, monkeypatch, tmp_path):
    """The same pretend internet over https, with a certificate that nobody trusts."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "jobs.example")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder(name, name, key.public_key(), x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("jobs.example")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    file = tmp_path / "both.txt"
    private = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    file.write_bytes(private + certificate.public_bytes(Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(file)
    web.server.socket = context.wrap_socket(web.server.socket, server_side=True)
    web.pages["/"] = (200, HTML, PAGE)
    return web


def test_certificate_that_windows_does_not_trust_is_refused(secure_web):
    refused("https://jobs.example/", "could not be opened")
    assert secure_web.requests == []


def test_windows_checks_certificates():
    """Python's own check fails for websites whose root Windows has not used yet."""
    assert isinstance(job_link._secure_context(), truststore.SSLContext)


@pytest.mark.parametrize("slow", [False, True])
def test_secure_page_is_read_and_stops_on_time(secure_web, monkeypatch, slow):
    monkeypatch.setattr(job_link, "_secure_context", ssl._create_unverified_context)
    if not slow:
        assert read_job_link("https://jobs.example/").title == "Data & Insight Analyst"
        return
    monkeypatch.setattr(job_link, "MOST_SECONDS", 1)
    secure_web.slow = True
    started = time.monotonic()
    refused("https://jobs.example/", "too long")
    assert time.monotonic() - started < 2.5


# --- The route -------------------------------------------------------------


@pytest.fixture
def client():
    return TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")


def test_route_returns_the_job(web, client):
    web.pages["/"] = (200, HTML, PAGE)
    response = client.post("/job-link", json={"url": "http://jobs.example/"})

    assert response.status_code == 200
    assert response.json()["title"] == "Data & Insight Analyst"


def test_route_refuses_a_cv(web, client):
    response = client.post("/job-link", json={"url": "http://jobs.example/", "cv_text": "Morgan Example"})

    assert response.status_code == 422
    assert web.requests == [] and "Morgan" not in response.text


def test_route_is_only_for_our_own_panel(web, client):
    sent = {"url": "http://jobs.example/"}
    response = client.post("/job-link", json=sent, headers={"Origin": "https://example.com"})

    assert response.status_code == 403
    assert web.requests == []


# --- A page that is open in Chrome -----------------------------------------


def no_internet(monkeypatch):
    def opened(*args, **options):
        raise AssertionError("the internet was used")

    monkeypatch.setattr(job_link, "_load", opened)
    monkeypatch.setattr(socket, "getaddrinfo", opened)


def test_open_page_is_read_without_the_internet(monkeypatch, client):
    no_internet(monkeypatch)
    response = client.post("/job-page", json={"html": PAGE})

    assert response.status_code == 200
    job = response.json()
    assert job["title"] == "Data & Insight Analyst"
    assert "SQL" in job["text"]
    assert "Cookies" not in job["text"] and "secret script" not in job["text"]


def test_open_page_without_a_job_is_refused(client):
    page = "<title>Feed</title><main><p>" + "Someone liked a post about a holiday. " * 20 + "</p></main>"
    with pytest.raises(LinkError, match="No job description"):
        read_job_page(page)

    assert client.post("/job-page", json={"html": page}).status_code == 422


def test_open_page_has_its_own_size_limit(client):
    filler = "<p>x</p>" * (config.MAX_TEXT_BYTES // 8)
    assert client.post("/job-page", json={"html": PAGE + filler}).status_code == 200
    assert client.post("/job-page", json={"html": PAGE + filler * 2}).status_code == 413


def test_open_page_is_only_for_our_own_panel(client):
    sent = {"html": PAGE}
    assert client.post("/job-page", json=sent, headers={"Origin": "https://example.com"}).status_code == 403
    assert client.post("/job-page", json=sent | {"cv_text": "Morgan Example"}).status_code == 422


def test_scoring_never_uses_the_internet(monkeypatch, client):
    def blocked(*args, **options):
        raise AssertionError("a link was opened")

    monkeypatch.setattr(job_link, "_load", blocked)
    sent = {"cv_text": "Morgan Example\nSkills\nSQL", "job_description": "https://jobs.example/job/1"}

    assert client.post("/score", json=sent).status_code == 200


@pytest.mark.parametrize(
    "location, place",
    [
        ({"address": {"addressLocality": "Dublin", "addressCountry": "IE"}}, "Dublin, Ireland"),
        ({"address": {"addressLocality": "Pune", "addressCountry": {"@type": "Country", "name": "India"}}}, "Pune, India"),
        ([{"address": {"addressCountry": "DE"}}, {"address": {"addressCountry": "FR"}}], "Germany; France"),
        ("Leeds", ""),
        (None, ""),
    ],
)
def test_place_of_the_job_is_read(location, place):
    posting = {"@type": "JobPosting", "title": "Chef", "description": LINES, "jobLocation": location}
    page = f'<script type="application/ld+json">{json.dumps(posting)}</script>'

    assert read_job_page(page).place == place
