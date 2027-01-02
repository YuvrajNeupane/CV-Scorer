import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from make_files import simple_pdf
from scripts.build_panel import built_stamp, source_stamp
from server import config, rewrite
from server.checks import SAME_OPENING, Check
from server.details import _WRITING, Finding
from server.main import app

LOCAL_URL = f"http://{config.HOST}:{config.PORT}"
FIXTURES = Path(__file__).parent / "fixtures"
SOURCE = Path(__file__).parent.parent / "panel-src" / "src"


def sources():
    return {path.name: path.read_text(encoding="utf-8") for path in SOURCE.rglob("*.ts*")}


@pytest.fixture
def client():
    return TestClient(app, base_url=LOCAL_URL)


def test_home_page_opens_the_panel(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.url.path == "/panel/"
    assert "Our own estimate, not an employer's ATS score." in client.get("/panel/panel.js").text


def test_every_file_the_page_needs_is_served_from_here(client):
    page = client.get("/panel/").text
    files = re.findall(r'(?:src|href)="([^"]+)"', page)

    assert files == ["data:,", "panel.css", "panel.js"]
    for file in files:
        assert file == "data:," or client.get(f"/panel/{file}").status_code == 200


@pytest.mark.parametrize("path", ["/panel/", "/panel/panel.js"])
def test_browser_checks_for_an_updated_page(client, path):
    assert client.get(path).headers["Cache-Control"] == "no-cache"


def test_browser_neither_spell_checks_nor_saves_the_cv(client):
    boxes = [box for text in sources().values() for box in re.findall(r"<(?:Textarea|input)\b.*?/>", text, re.S)]
    typed = [box for box in boxes if 'type="file"' not in box]

    assert '<body spellcheck="false">' in client.get("/panel/").text
    assert len(typed) == 4  # the CV, the job, the country, and the gaps in a new bullet
    assert all('autoComplete="off"' in box for box in typed)


def brightness(colour):
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_words_are_easy_to_read_in_both_themes(theme):
    css = (SOURCE / "index.css").read_text(encoding="utf-8")
    light, dark = css.split("\n@media (prefers-color-scheme: dark)")
    colours = dict(re.findall(r"--([\w-]+): (#\w{6});", light))
    if theme == "dark":
        colours |= dict(re.findall(r"--([\w-]+): (#\w{6});", dark))

    backs = ("background", "card", "muted", "accent")
    pairs = [(front, back) for front in ("foreground", "muted-foreground") for back in backs]
    pairs += [("primary-foreground", "primary"), ("destructive", "card")]
    for front, back in pairs:
        high, low = sorted((brightness(colours[front]), brightness(colours[back])), reverse=True)
        assert (high + 0.05) / (low + 0.05) >= 4.5, f"{front} on {back}"
    assert colours["primary"] == "#1c7a51"


def test_panel_is_built_from_the_latest_source():
    assert built_stamp() == source_stamp(), "Run: python scripts/build_panel.py"


def test_page_contacts_no_other_website(client):
    server = f"http://127.0.0.1:{config.PORT}"
    policy = re.search(r'content="(default-src[^"]+)"', client.get("/panel/").text)[1]
    assert policy == (
        f"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self' {server}; "
        "img-src data:; form-action 'none'; base-uri 'none'"
    )

    # React names these, but never opens them. The first is a hint in the job box, and the
    # second completes a job link that was pasted without https.
    names = {"https://…", "https://${", "https://react.dev/errors/", "http://www.w3.org/", "https://tailwindcss.com"}
    for file in ("panel.js", "panel.css"):
        text = (config.PANEL_PATH / file).read_text(encoding="utf-8")
        for link in re.findall(r"https?://[^\s\"'`]*", text):
            assert link == server or any(link.startswith(name) for name in names), link
    assert not re.search(r"@import|url\(", text)


def test_panel_stores_nothing():
    for name, text in sources().items():
        assert not re.search(r"localStorage|sessionStorage|indexedDB|cookie|caches|console\.", text), name


def test_language_model_is_only_asked_after_improve(client, monkeypatch):
    def asked(*args, **options):
        raise AssertionError("the language model was asked")

    monkeypatch.setattr(rewrite, "improve", asked)
    monkeypatch.setattr(rewrite.ollama, "start", asked)
    cv = (FIXTURES / "cvs" / "it_support.txt").read_text(encoding="utf-8")
    for body in ({"cv_text": cv}, {"cv_text": cv, "job_description": "IT Support\nWindows and SQL"}):
        assert client.post("/score", json=body).status_code == 200
    assert client.post("/detect", json={"text": cv}).status_code == 200

    app_source = sources()["App.tsx"]
    improve = app_source[app_source.index("function onImprove") : app_source.index("function onReplace")]
    assert "".join(sources().values()).count('"/rewrite"') == improve.count('"/rewrite"') == 1


def test_cv_is_never_sent_with_a_job_link():
    calls = re.findall(r'"/job-link", ({.*?})', "".join(sources().values()))

    assert calls == ["{ url: wanted.url }"]


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_page_may_use_the_server(host):
    origin = f"http://{host}:{config.PORT}"
    client = TestClient(app, base_url=origin)

    response = client.post("/extract", content=simple_pdf(), headers={"Origin": origin})

    assert response.status_code == 200


def test_only_panel_files_are_served(client):
    assert client.get("/panel/../server/config.py").status_code == 404
    assert client.get("/panel/%2e%2e/CLAUDE.md").status_code == 404


def test_panel_and_server_have_the_same_version():
    """Otherwise the panel asks everyone to restart the server, again and again."""
    assert re.findall(r'const VERSION = "(\d+)"', sources()["server.ts"]) == [config.VERSION]


def test_refresh_keeps_the_job_the_role_and_the_suggestions():
    """It replaced a Reset button, which threw all of them away."""
    app_source = sources()["App.tsx"]
    refresh = app_source[app_source.index("async function refresh") : app_source.index("async function onRole")]

    assert "Reset" not in "".join(sources().values())
    assert not re.search(r"goToStart|setBetter|job\.current|role", refresh)
    assert 'aria-label="Read the CV and score it again"' in app_source


def test_panel_knows_every_field_of_a_finding():
    fields = re.search(r"export type Finding = {(.*?)\n}", sources()["CvPanel.tsx"], re.S)[1]

    assert set(re.findall(r"^  (\w+)\??:", fields, re.M)) == set(Finding.__dataclass_fields__)
    # A check has the fields that name bullets too.
    assert {"items", "bullets", "where", "problem"} <= set(Check.__dataclass_fields__)


def test_other_verbs_are_offered_for_the_problems_that_the_server_names():
    listed = re.search(r"OPENING_PROBLEMS = \[(.*?)\]", sources()["CvPanel.tsx"])[1]

    assert re.findall(r'"([^"]+)"', listed)[0] == SAME_OPENING
    assert re.findall(r'"([^"]+)"', listed)[1] in str(_WRITING)


def test_only_a_real_button_says_improve():
    """In the full CV check, "Improve" was a label that looked like a button and did nothing."""
    extras = sources()["Extras.tsx"]

    assert '"Improve"' not in extras
    assert "problem.bullets.length > 0 && <GoToBullets" in extras
    button = sources()["CvPanel.tsx"].split("export function GoToBullets")[1].split("\n}\n")[0]
    assert "<Button" in button and "onClick={() => onJump(problem)}" in button


def test_score_route_passes_on_what_is_known_about_the_layout(client):
    cv = (FIXTURES / "cvs" / "it_support.txt").read_text(encoding="utf-8")
    page = "There is a table on page 2."
    sent = {"cv_text": cv, "layout_warnings": ["table"], "layout_messages": {"table": page}}

    parts = client.post("/score", json=sent).json()["parts"]

    assert page in [item["reason"] for part in parts for item in part["details"]]
