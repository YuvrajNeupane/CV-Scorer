"""Builds small PDF and Word files in memory. Every person here is invented."""

from io import BytesIO

import docx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

PAGE_WIDTH, PAGE_HEIGHT = 595, 842


def text_at(x, y, text, size=10):
    """Place a line of text, with y measured down from the top of the page."""
    raw = text.encode("cp1252")
    for special in (b"\\", b"(", b")"):
        raw = raw.replace(special, b"\\" + special)
    return b"BT /F1 %g Tf %g %g Td (%s) Tj ET" % (size, x, PAGE_HEIGHT - y, raw)


def column(x, y, lines, size=10, leading=14):
    return [text_at(x, y + i * leading, line, size) for i, line in enumerate(lines)]


def grid(x, y, column_widths, row_height, rows):
    """Draw the lines of a table with this many rows."""
    width, height = sum(column_widths), row_height * rows
    top = PAGE_HEIGHT - y
    drawing = [
        b"%g %g m %g %g l S" % (x, top - i * row_height, x + width, top - i * row_height)
        for i in range(rows + 1)
    ]
    for i in range(len(column_widths) + 1):
        line_x = x + sum(column_widths[:i])
        drawing.append(b"%g %g m %g %g l S" % (line_x, top, line_x, top - height))
    return drawing


def dot(x, y, size=3):
    """Draw a small filled circle, centred on x and y."""
    r, k, y = size / 2, size * 0.276, PAGE_HEIGHT - y
    curves = [
        (x + r, y + k, x + k, y + r, x, y + r),
        (x - k, y + r, x - r, y + k, x - r, y),
        (x - r, y - k, x - k, y - r, x, y - r),
        (x + k, y - r, x + r, y - k, x + r, y),
    ]
    start = b"%g %g m " % (x + r, y)
    return start + b" ".join(b"%g %g %g %g %g %g c" % curve for curve in curves) + b" f"


def full_page_picture():
    return [
        b"q %d 0 0 %d 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x80 EI Q" % (PAGE_WIDTH, PAGE_HEIGHT)
    ]


def make_pdf(*pages, locked=False):
    """Build a PDF. Each page is a list made with the functions above."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count %d /Kids [%s] >>"
        % (len(pages), b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(len(pages)))),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for i, page in enumerate(pages):
        content = b"\n".join(page)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
            b"/Resources << /Font << /F1 3 0 R >> >> >>" % (PAGE_WIDTH, PAGE_HEIGHT, 5 + 2 * i)
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))

    trailer = b"/Root 1 0 R"
    if locked:
        # These keys match no password, so an empty one is refused.
        keys = (b"11" * 32, b"22" * 32)
        objects.append(b"<< /Filter /Standard /V 1 /R 2 /O <%s> /U <%s> /P -4 >>" % keys)
        trailer += b" /Encrypt %d 0 R /ID [<00> <00>]" % len(objects)

    output = bytearray(b"%PDF-1.4\n")
    positions = []
    for number, content in enumerate(objects, start=1):
        positions.append(len(output))
        output += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    start = len(output)
    output += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    output += b"".join(b"%010d 00000 n \n" % position for position in positions)
    output += b"trailer\n<< /Size %d %s >>\nstartxref\n%d\n%%%%EOF" % (
        len(objects) + 1,
        trailer,
        start,
    )
    return bytes(output)


def save_docx(document):
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def add_text_box(paragraph, *lines):
    """Add a text box the way Word saves it, with a second copy for old versions."""
    content = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in lines)
    names = (
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
        'xmlns:v="urn:schemas-microsoft-com:vml"'
    )
    paragraph._p.append(
        parse_xml(
            f"<w:r {nsdecls('w')} {names}><mc:AlternateContent>"
            f'<mc:Choice Requires="wps"><w:drawing><wps:txbx>'
            f"<w:txbxContent>{content}</w:txbxContent></wps:txbx></w:drawing></mc:Choice>"
            f"<mc:Fallback><w:pict><v:textbox>"
            f"<w:txbxContent>{content}</w:txbxContent></v:textbox></w:pict></mc:Fallback>"
            f"</mc:AlternateContent></w:r>"
        )
    )


def add_content_control(document, text, showing_prompt=False):
    """Add a form field, as used by Word's own CV templates."""
    prompt = "<w:showingPlcHdr/>" if showing_prompt else ""
    document.element.body.insert(
        len(document.element.body) - 1,  # the last item holds the page settings
        parse_xml(
            f"<w:sdt {nsdecls('w')}><w:sdtPr>{prompt}</w:sdtPr><w:sdtContent>"
            f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:sdtContent></w:sdt>"
        ),
    )


CV_LINES = [
    "Morgan Example",
    "morgan@example.com | 07700 900123",
    "Summary",
    "Data analyst with five years of experience in retail and logistics reporting.",
    "Experience",
    "Data Analyst, Northwind Example Ltd",
    "• Built weekly sales reports in Excel and Power BI for twelve regional managers.",
    "• Cut report preparation time by 40% by automating the monthly data checks.",
    "Education",
    "BSc Mathematics, University of Exampleton",
]


def simple_docx():
    document = docx.Document()
    for line in CV_LINES:
        if line.startswith("• "):
            document.add_paragraph(line[2:], style="List Bullet")
        else:
            document.add_paragraph(line)
    return save_docx(document)


def simple_pdf():
    return make_pdf(column(50, 60, CV_LINES))
