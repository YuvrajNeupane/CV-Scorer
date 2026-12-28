import base64
import re
import shutil
import subprocess
import xml.etree.ElementTree as ElementTree
import zipfile
from io import BytesIO
from pathlib import Path

import docx
import pytest
from fastapi.testclient import TestClient

from make_files import add_content_control, add_text_box, save_docx, simple_docx
from scripts.build_panel import OFFICE_JS
from server import config
from server.extract import ExtractError, extract
from server.main import app

ADDIN = Path(__file__).parent.parent / "word-addin"
WORD_URL = f"https://localhost:{config.WORD_PORT}"
PACKAGE = "http://schemas.microsoft.com/office/2006/xmlPackage"


def as_open_document(docx_file):
    """Turn a .docx into the XML that Word gives an add-in for an open document."""
    parts = []
    with zipfile.ZipFile(BytesIO(docx_file)) as package:
        types = ElementTree.fromstring(package.read("[Content_Types].xml"))
        by_name = {item.get("PartName"): item.get("ContentType") for item in types}
        by_ending = {item.get("Extension"): item.get("ContentType") for item in types}
        for name in package.namelist():
            if name == "[Content_Types].xml":
                continue
            kind = by_name.get(f"/{name}") or by_ending[name.rsplit(".", 1)[-1]]
            data = package.read(name)
            if name.endswith((".xml", ".rels")):
                text = re.sub(r"^<\?xml.*?\?>", "", data.decode("utf-8-sig"), flags=re.S)
                content = f"<pkg:xmlData>{text}</pkg:xmlData>"
            else:
                content = f"<pkg:binaryData>{base64.b64encode(data).decode()}</pkg:binaryData>"
            parts.append(f'<pkg:part pkg:name="/{name}" pkg:contentType="{kind}">{content}</pkg:part>')
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<?mso-application progid="Word.Document"?>'
    return f'{head}<pkg:package xmlns:pkg="{PACKAGE}">{"".join(parts)}</pkg:package>'.encode()


def docx_with_everything():
    document = docx.Document(BytesIO(simple_docx()))
    document.sections[0].header.paragraphs[0].text = "Morgan Example, page 1"
    document.add_paragraph("A numbered line", style="List Number")
    table = document.add_table(1, 2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Excel", "Advanced"
    add_text_box(document.add_paragraph(), "In a text box")
    add_content_control(document, "In a form field")
    return save_docx(document)


def with_dead_links(docx_file):
    """Word leaves links like these when a picture or an add-in's data is lost."""
    kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
    result = BytesIO()
    with zipfile.ZipFile(BytesIO(docx_file)) as old, zipfile.ZipFile(result, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name.endswith(".rels"):
                links = (
                    f'<Relationship Id="dead1" Type="{kind}" Target="NULL"/>'
                    f'<Relationship Id="dead2" Type="{kind}" Target="../media/lost.png"/>'
                    f'<Relationship Id="web" Type="{kind}" Target="NULL" TargetMode="External"/>'
                )
                data = data.replace(b"</Relationships>", f"{links}</Relationships>".encode())
            new.writestr(name, data)
    return result.getvalue()


@pytest.mark.parametrize("as_sent", [bytes, as_open_document], ids=["saved", "open"])
def test_dead_links_are_ignored(as_sent):
    document = docx_with_everything()

    assert extract(as_sent(with_dead_links(document))) == extract(document)


@pytest.fixture
def client():
    return TestClient(app, base_url=WORD_URL)


@pytest.mark.parametrize("make", [simple_docx, docx_with_everything])
def test_open_document_reads_the_same_as_the_saved_file(make):
    file = make()

    assert extract(as_open_document(file)) == extract(file)


def test_damaged_document_gives_a_clear_message():
    with pytest.raises(ExtractError, match="could not be read"):
        extract(as_open_document(simple_docx())[:-500])


def test_document_cannot_pull_in_other_files():
    secret = Path(__file__).as_uri()
    document = as_open_document(simple_docx()).decode()
    attack = f'<!DOCTYPE x [<!ENTITY steal SYSTEM "{secret}">]><pkg:package'
    document = document.replace("<pkg:package", attack, 1).replace("Morgan", "&steal;", 1)

    try:
        text = extract(document.encode()).text
    except ExtractError:
        return
    assert "cannot_pull_in" not in text


def test_word_may_use_the_server(client):
    file = as_open_document(simple_docx())

    response = client.post("/extract", content=file, headers={"Origin": WORD_URL})

    assert response.status_code == 200


def test_page_is_served_with_everything_it_needs(client):
    page = client.get("/word/index.html").text
    files = re.findall(r'(?:src|href)="([^"]+)"', page)

    assert files == ["data:,", "../panel/panel.css", OFFICE_JS, "../panel/panel.js"]
    for file in files:
        if file not in ("data:,", OFFICE_JS):
            assert client.get(f"/word/{file}").status_code == 200, file


def test_page_can_only_send_data_to_this_server(client):
    page = client.get("/word/index.html").text
    policy = re.search(r'content="(default-src[^"]+)"', page)[1]

    assert "default-src 'none'" in policy and "connect-src 'self';" in policy
    assert "form-action 'none'" in policy
    others = set(re.findall(r"https?://[^\s\";]+", page))
    assert others == {OFFICE_JS, OFFICE_JS.removesuffix("office.js")}


def test_changes_are_noticed_without_events_from_word():
    """The score never changed when Word sent no event for an edit."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed")
    result = subprocess.run(
        [node, "--test", str(Path(__file__).parent / "watch_text.test.mjs")],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_change_in_the_text_is_described():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed")
    result = subprocess.run(
        [node, "--test", str(Path(__file__).parent / "changes.test.mjs")],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr


WORK = [
    "Helped with moving laptops to Windows 11",
    "Supported users with printers and passwords",
    "Resolved 30 tickets a week in ServiceNow, so that staff could keep working",
]
BETTER = "Moved 60 laptops to Windows 11 for the sales team, so that everyone kept working"


def open_cv(work, marked=None):
    """A CV that is open in Word. Lines that are not in "marked" have no bullet."""
    document = docx.Document()
    for line in ("Robin Placeholder", "robin@example.com | 07700 900123", "Experience",
                 "IT Support Technician, Northwind Example Ltd", "Jul 2019 – Present"):  # fmt: skip
        document.add_paragraph(line)
    for line in work:
        document.add_paragraph(line, style="List Bullet" if marked is None or line in marked else None)
    for line in ("Education", "BSc Computing, University of Exampleton", "Skills", "Windows 11, ServiceNow"):
        document.add_paragraph(line)
    return as_open_document(save_docx(document))


def scored(client, xml):
    read = client.post("/extract", content=xml).json()
    return client.post("/score", json={"cv_text": read["text"], "layout_warnings": []}).json()


def test_editing_a_bullet_in_word_moves_the_score(client):
    before = scored(client, open_cv(WORK))
    after = scored(client, open_cv([BETTER, *WORK[1:]]))

    assert [bullet["text"] for bullet in before["bullets"]] == WORK
    assert after["bullets"][0]["text"] == BETTER
    assert after["bullets"][0]["score"] > before["bullets"][0]["score"]
    assert after["bullets"][1:] == before["bullets"][1:]
    assert after["total"] > before["total"]
    assert scored(client, open_cv(WORK)) == before  # undone


@pytest.mark.parametrize("place", [0, 1, 2, 3])
def test_a_pasted_line_is_a_bullet_of_its_own(client, place):
    """Pasting into Word often loses the bullet mark. The line was ignored or joined to another."""
    work = [*WORK[:place], BETTER, *WORK[place:]]
    result = scored(client, open_cv(work, marked=WORK))

    texts = [bullet["text"] for bullet in result["bullets"]]
    assert set(WORK) <= set(texts), "the other bullets stay as they are"
    if place:
        assert texts == work


def test_what_follows_a_list_is_not_part_of_its_last_bullet():
    text = extract(open_cv(WORK)).text

    assert f"• {WORK[-1]}\n\nEducation\n" in text


def test_every_read_and_every_look_asks_word_again():
    source = (ADDIN.parent / "panel-src/src/hosts/word.ts").read_text(encoding="utf-8")
    read, look = source.split("watch(changed, trouble)")

    assert "body.getOoxml()" in read and "bodyText(context)" in look
    assert "onParagraph" not in source
    # A read that failed is forgotten, so that the next look tries again.
    assert len(re.findall(r"catch.*?{\s+known = null\b", read)) == read.count("catch {") + read.count("catch (") == 2


def test_manifest_points_to_this_server():
    manifest = ElementTree.parse(ADDIN / "manifest.xml").getroot()
    urls = [
        item.get("DefaultValue")
        for item in manifest.iter()
        if (item.get("DefaultValue") or "").startswith("http")
    ]

    assert urls
    for url in urls:
        if url.startswith(f"{WORD_URL}/word/"):
            assert (ADDIN / url.removeprefix(f"{WORD_URL}/word/")).is_file(), url
        else:
            assert url == "https://github.com/YuvrajNeupane/CV-Scorer"
