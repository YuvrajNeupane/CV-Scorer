import base64
import logging
import zipfile
from io import BytesIO

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt

from make_files import (
    CV_LINES,
    PAGE_HEIGHT,
    PAGE_WIDTH,
    add_content_control,
    add_text_box,
    column,
    dot,
    full_page_picture,
    grid,
    make_pdf,
    save_docx,
    simple_docx,
    simple_pdf,
    text_at,
)
from server import extract as extract_module
from server.extract import ExtractError, extract

SIDEBAR = [
    "Contact",
    "07700 900123",
    "morgan@example.com",
    "Skills",
    "Python",
    "SQL",
    "Power BI",
    "Languages",
    "English",
    "Nepali",
]
MAIN = [
    "Experience",
    "Data Analyst, Northwind Example Ltd",
    "• Built weekly sales reports for regional managers",
    "and shared them with the finance team.",
    "• Automated the monthly data checks.",
    "Junior Analyst, Contoso Example plc",
    "• Cleaned survey data for a national study.",
    "• Wrote guides for new starters.",
    "Education",
    "BSc Mathematics, University of Exampleton",
    "Projects",
    "Bus timetable dashboard",
]


def codes(result):
    return [warning["code"] for warning in result.warnings]


# --- Both file types -------------------------------------------------------


@pytest.mark.parametrize("make_file", [simple_pdf, simple_docx])
def test_simple_cv_is_complete_and_in_order(make_file):
    result = extract(make_file())

    # In a Word file, there is an empty line after the last bullet of a list.
    assert [line for line in result.text.splitlines() if line] == CV_LINES
    assert result.warnings == []


def test_same_file_always_gives_the_same_result():
    data = make_pdf(column(50, 60, SIDEBAR) + column(220, 63, MAIN))

    assert extract(data) == extract(data)


# --- PDF layout ------------------------------------------------------------


@pytest.mark.parametrize("offset", [0, 5], ids=["rows line up", "rows do not line up"])
def test_sidebar_is_read_before_main_column(offset):
    heading = [text_at(50, 50, "Morgan Example, data analyst for retail and logistics teams", 16)]
    page = heading + column(50, 90, SIDEBAR) + column(220, 90 + offset, MAIN)

    result = extract(make_pdf(page))

    assert result.text.splitlines()[1:] == SIDEBAR + MAIN
    assert codes(result) == ["columns"]
    assert "page 1" in result.warnings[0]["message"]


def test_sidebar_on_the_right_does_not_split_the_main_column():
    page = column(50, 90, MAIN + ["Hobbies", "Chess"]) + column(400, 90, SIDEBAR)

    result = extract(make_pdf(page))

    assert result.text.splitlines() == MAIN + ["Hobbies", "Chess"] + SIDEBAR


def test_three_columns_are_read_one_at_a_time():
    columns = [[f"{name} line {i}" for i in range(14)] for name in ("First", "Second", "Third")]
    page = [item for i, lines in enumerate(columns) for item in column(50 + 180 * i, 60, lines)]

    result = extract(make_pdf(page))

    assert result.text.splitlines() == sum(columns, [])
    assert codes(result) == ["columns"]


def test_full_width_text_after_columns_comes_last():
    ending = "References are available on request from two previous managers at any time you like."
    page = column(50, 60, SIDEBAR) + column(220, 60, MAIN) + [text_at(50, 260, ending)]

    assert extract(make_pdf(page)).text.splitlines() == SIDEBAR + MAIN + [ending]


def test_dates_on_the_right_stay_with_their_job():
    page = []
    for job in range(5):
        y = 60 + job * 70
        page += [text_at(50, y, f"Analyst {job}, Example Ltd"), text_at(450, y, "Jul 2019 – Sep 2025")]
        page += column(50, y + 14, ["• Made reports.", "• Checked data.", "• Ran training."])

    result = extract(make_pdf(page))

    assert result.text.splitlines()[0] == "Analyst 0, Example Ltd Jul 2019 – Sep 2025"
    assert result.text.count("Example Ltd Jul 2019 – Sep 2025") == 5
    assert result.warnings == []


def test_dates_in_the_left_margin_stay_with_their_job():
    page = []
    for job in range(7):
        y = 60 + job * 70
        page.append(text_at(50, y, "2019 – 2025"))
        page += column(180, y, [f"Analyst {job}", "• Made reports.", "• Checked data.", "• Ran it."])

    result = extract(make_pdf(page))

    assert result.text.splitlines()[:3] == ["2019 – 2025 Analyst 0", "• Made reports.", "• Checked data."]
    assert result.warnings == []


def test_list_of_pairs_is_read_across_with_a_warning():
    labels = ["Tools", "Languages", "Databases", "Reporting", "Cloud", "Methods", "Testing"]
    values = ["Excel", "Python", "PostgreSQL", "Power BI", "Azure", "Agile", "pytest"]
    page = column(50, 60, labels) + column(200, 60, values)

    result = extract(make_pdf(page))

    assert result.text.splitlines() == [f"{a} {b}" for a, b in zip(labels, values)]
    assert codes(result) == ["columns"]


def test_pdf_table_gives_a_warning():
    page = column(50, 60, CV_LINES) + grid(50, 300, [150, 150], 20, 3)
    for row, (skill, years) in enumerate([("Skill", "Years"), ("Python", "Five"), ("SQL", "Four")]):
        page += [text_at(55, 314 + row * 20, skill), text_at(205, 314 + row * 20, years)]

    result = extract(make_pdf(page))

    assert codes(result) == ["table"]
    assert result.text.splitlines()[-2:] == ["Python Five", "SQL Four"]


def test_box_around_text_is_not_called_a_table():
    page = column(50, 60, CV_LINES) + grid(40, 40, [500], 200, 1)

    assert extract(make_pdf(page)).warnings == []


def test_scanned_pdf_gives_a_warning():
    result = extract(make_pdf(full_page_picture()))

    assert result.text == ""
    assert codes(result) == ["no_text"]


def test_one_scanned_page_is_named():
    result = extract(make_pdf(column(50, 60, CV_LINES), full_page_picture()))

    assert result.text.splitlines() == CV_LINES
    assert codes(result) == ["no_text"]
    assert "page 2" in result.warnings[0]["message"]


def test_bold_made_by_printing_twice_is_read_once():
    page = column(50, 60, CV_LINES)

    assert extract(make_pdf(page + page)).text.splitlines() == CV_LINES


def test_bullets_drawn_as_shapes_are_read():
    lines = ["Built weekly sales reports", "Cut report time by 40%", "Ran training for starters"]
    page = column(60, 60, lines) + [dot(50, 57 + 14 * i) for i in range(3)]

    assert extract(make_pdf(page)).text.splitlines() == [f"• {line}" for line in lines]


def test_other_dots_are_not_bullets():
    page = column(60, 60, ["Python programming", "Excel and Power BI", "Exampleton"])
    page += [dot(170 + 8 * i, 57) for i in range(5)] + [text_at(212, 60, "expert")]  # a rating
    page += [dot(120, 85), text_at(126, 88, "Remote")]  # a separator between two words

    assert "•" not in extract(make_pdf(page)).text


# --- Tidying ---------------------------------------------------------------


@pytest.mark.parametrize("bullet", ["\uf0b7", "●", "▪", "(cid:127)", "o", "•"])
def test_bullets_all_look_the_same(bullet):
    assert extract_module._tidy([f"{bullet} Built reports"]) == "• Built reports"


def test_bullet_on_its_own_line_joins_the_next():
    assert extract_module._tidy(["\uf0b7", "Built reports"]) == "• Built reports"


def test_odd_spaces_and_hidden_characters_are_tidied():
    assert extract_module._tidy(["Power\u00a0BI\u200b  and\tSQL"]) == "Power BI and SQL"


def test_ordinary_words_starting_with_o_are_kept():
    assert extract_module._tidy(["of the team", "on time"]) == "of the team\non time"


# --- Word layout -----------------------------------------------------------


def word_file(*extra_lines):
    document = docx.Document()
    for line in CV_LINES[:4] + list(extra_lines):
        document.add_paragraph(line)
    return document


def test_word_table_is_read_in_place():
    document = word_file()
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(table._cells, ["Python", "Five years", "SQL", "Four years"]):
        cell.text = text
    document.add_paragraph("Education")

    result = extract(save_docx(document))

    assert result.text.splitlines()[-3:] == ["Python Five years", "SQL Four years", "Education"]
    assert codes(result) == ["table"]


def test_word_table_used_as_columns_is_read_one_cell_at_a_time():
    document = word_file()
    cells = document.add_table(rows=1, cols=2).rows[0].cells
    cells[0].text, cells[1].text = "\n".join(SIDEBAR), "\n".join(MAIN)

    lines = [line for line in extract(save_docx(document)).text.splitlines() if line]
    assert lines[4:] == SIDEBAR + MAIN


def test_merged_cells_are_read_once():
    document = word_file()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 2)).text = "Certifications"

    assert extract(save_docx(document)).text.count("Certifications") == 1


def test_text_box_is_read_once_with_a_warning():
    document = word_file()
    add_text_box(document.paragraphs[0], "Skills", "Power BI")

    result = extract(save_docx(document))

    assert result.text.splitlines()[:3] == [CV_LINES[0], "Skills", "Power BI"]
    assert result.text.count("Power BI") == 1
    assert codes(result) == ["text_box"]


def test_template_fields_are_read_but_their_prompts_are_not():
    document = word_file()
    add_content_control(document, "Certified Example Analyst")
    add_content_control(document, "Click here to enter text", showing_prompt=True)

    text = extract(save_docx(document)).text

    assert text.splitlines()[-1] == "Certified Example Analyst"
    assert "Click here" not in text


def test_header_comes_first_and_footer_last():
    document = word_file()
    document.sections[0].header.paragraphs[0].text = "Header contact line"
    document.sections[0].footer.paragraphs[0].text = "Footer line"

    lines = extract(save_docx(document)).text.splitlines()

    assert lines == ["Header contact line", *CV_LINES[:4], "Footer line"]


def test_word_columns_give_a_warning():
    document = word_file()
    document.sections[0]._sectPr.find(qn("w:cols")).set(qn("w:num"), "2")

    assert codes(extract(save_docx(document))) == ["columns"]


def test_deleted_text_is_left_out_and_added_text_is_kept():
    document = word_file("Managed ")
    for tag, inner in (("del", "delText"), ("ins", "t")):
        document.paragraphs[-1]._p.append(
            parse_xml(
                f'<w:{tag} {nsdecls("w")} w:id="1" w:author="Example">'
                f"<w:r><w:{inner}>{tag} words</w:{inner}></w:r></w:{tag}>"
            )
        )

    assert extract(save_docx(document)).text.splitlines()[-1] == "Managed ins words"


def test_numbered_list_is_not_marked_as_bullets():
    document = word_file()
    document.add_paragraph("First step", style="List Number")

    assert extract(save_docx(document)).text.splitlines()[-1] == "First step"


def test_word_file_without_text_gives_a_warning():
    assert codes(extract(save_docx(docx.Document()))) == ["no_text"]


# --- Files that cannot be read ---------------------------------------------


def zip_file(**files):
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as package:
        for name, content in files.items():
            package.writestr(name.replace("__", "/"), content)
    return stream.getvalue()


@pytest.mark.parametrize(
    ("data", "status", "words"),
    [
        (b"", 400, "empty"),
        (b"just some text", 415, "not a PDF"),
        (b"%PDF-1.4 damaged", 422, "damaged"),
        (make_pdf(column(50, 60, CV_LINES), locked=True), 422, "password"),
        (b"PK\x03\x04 damaged", 422, "damaged"),
        (zip_file(xl__workbook="x"), 415, "not a PDF"),
        (zip_file(word__document="x"), 422, "damaged"),
        (b"\xd0\xcf\x11\xe0 old file", 415, ".docx"),
        (b"\xd0\xcf\x11\xe0" + "EncryptedPackage".encode("utf-16-le"), 422, "password"),
    ],
    ids=[
        "empty",
        "text file",
        "damaged PDF",
        "locked PDF",
        "damaged zip",
        "spreadsheet",
        "damaged DOCX",
        "old DOC",
        "locked DOCX",
    ],
)
def test_unreadable_files_get_a_clear_message(data, status, words):
    with pytest.raises(ExtractError) as caught:
        extract(data)

    assert caught.value.status == status
    assert words in caught.value.message


def test_word_file_that_unpacks_to_a_huge_size_is_refused(monkeypatch):
    monkeypatch.setattr(extract_module, "MAX_UNPACKED_BYTES", 1000)

    with pytest.raises(ExtractError) as caught:
        extract(simple_docx())

    assert caught.value.status == 413


def test_errors_and_logs_never_contain_cv_text(monkeypatch, caplog):
    def fail(rows):
        raise ValueError(f"Problem near {rows[0][0]['text']}")

    monkeypatch.setattr(extract_module, "_in_reading_order", fail)
    with caplog.at_level(logging.DEBUG, logger="server"), pytest.raises(ExtractError) as caught:
        extract(simple_pdf())

    assert "ValueError" in caplog.text
    assert "Morgan" not in caplog.text + caught.value.message
    assert caught.value.__cause__ is None


# --- Photos ----------------------------------------------------------------


def picture(width, height):
    return b"q %d 0 0 %d 60 700 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x80 EI Q" % (width, height)


@pytest.mark.parametrize(
    "size, is_photo",
    [((90, 110), True), ((12, 12), False), ((400, 60), False), ((PAGE_WIDTH, PAGE_HEIGHT), False), (None, False)],
)
def test_photo_in_a_pdf_is_noticed(size, is_photo):
    page = column(50, 200, CV_LINES) + ([picture(*size)] if size else [])

    assert extract(make_pdf(page)).has_picture is is_photo


@pytest.mark.parametrize("size, is_photo", [((90, 110), True), ((12, 12), False), ((400, 60), False)])
@pytest.mark.parametrize("place", ["text", "header"])
def test_photo_in_a_word_file_is_noticed(size, is_photo, place):
    image = BytesIO(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg=="
        )
    )
    document = docx.Document()
    for line in CV_LINES:
        document.add_paragraph(line)
    container = document if place == "text" else document.sections[0].header
    container.add_paragraph().add_run().add_picture(image, Pt(size[0]), Pt(size[1]))

    assert extract(save_docx(document)).has_picture is is_photo
