"""Turn a PDF or Word file into plain text, with warnings about its layout.

The text may be a real CV, so nothing here writes it to disk or to a log.

To see what is read from a file:
    python -m server.extract private/my-cv.pdf
"""

import logging
import re
import sys
import unicodedata
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from statistics import median
from xml.sax.saxutils import quoteattr

import docx
import pdfplumber
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.oxml.ns import qn
from lxml import etree
from pdfminer.pdfdocument import PDFEncryptionError
from pdfplumber.utils.exceptions import PdfminerException

from server.bullets import looks_like_bullet

logger = logging.getLogger(__name__)

# pdfminer prints notes about unusual fonts that mean nothing to the user.
logging.getLogger("pdfminer").setLevel(logging.ERROR)

# Fewer characters than this means there is no real text, only a stray number.
MIN_TEXT_CHARACTERS = 20

# A small Word file can unpack to an enormous size, so stop before that.
MAX_UNPACKED_BYTES = 100 * 1024 * 1024

COLUMNS = "columns"
TABLE = "table"
NO_TEXT = "no_text"
TEXT_BOX = "text_box"
UNREADABLE_CHARACTERS = "unreadable_characters"


@dataclass
class Extraction:
    text: str
    warnings: list[dict[str, str]] = field(default_factory=list)
    # Something the size and shape of a photo. Some countries expect one, others do not.
    has_picture: bool = False

    def warn(self, code: str, message: str) -> None:
        self.warnings.append({"code": code, "message": message})


class ExtractError(Exception):
    """The file cannot be read. The message is safe to show to the user."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def extract(data: bytes) -> Extraction:
    """Read a PDF or DOCX, recognised by its content and not by its name."""
    if not data:
        raise ExtractError(400, "The file is empty.")

    if b"%PDF-" in data[:1024]:
        reader = _read_pdf
    elif data.startswith(b"PK\x03\x04"):
        reader = _read_docx
    elif data.startswith(b"<?xml") and _FLAT_WORD in data[:1000]:
        reader = _read_open_document
    elif data.startswith(b"\xd0\xcf\x11\xe0"):
        # Old Word files and password-protected new ones share this format.
        if "EncryptedPackage".encode("utf-16-le") in data:
            raise ExtractError(
                422, "This Word file is password-protected. Save a copy without a password."
            )
        raise ExtractError(
            415, "This looks like an old .doc file. Open it in Word and save it as .docx."
        )
    else:
        raise ExtractError(415, "This is not a PDF or a Word (.docx) file.")

    try:
        return reader(data)
    except ExtractError:
        raise
    except Exception as error:
        # The error itself could quote the CV, so record only what kind it was.
        logger.warning("Could not read a file: %s", type(error).__name__)
        raise ExtractError(
            422, "This file could not be read. It may be damaged. Try saving it again."
        ) from None


# --- Tidying text ----------------------------------------------------------

_UNREADABLE = "\N{REPLACEMENT CHARACTER}"
_CID = r"\(cid:\d+\)"  # what pdfminer writes when a font does not name a character
_PRIVATE_USE = "\ue000-\uf8ff"  # icons, and bullets from the Symbol font
_BULLET_AT_START = re.compile(rf"^\s*(?:[{_PRIVATE_USE}•●▪■◦‣⁃∙·○◆❖➢►➤✓✔]|{_CID}|o(?=\s))\s*")
_INVISIBLE = re.compile("[\x00-\x08\x0e-\x1f\u00ad\u200b-\u200f\u2060\ufeff]")


def _tidy(lines: list[str]) -> str:
    """Give both file types the same bullets and spacing."""
    tidied: list[str] = []
    for line in "\n".join(lines).splitlines():
        line = _INVISIBLE.sub("", unicodedata.normalize("NFC", line))
        line = _BULLET_AT_START.sub("• ", line)
        line = re.sub(_CID, _UNREADABLE, line)
        line = re.sub(f"[{_PRIVATE_USE}]", " ", line)
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        if tidied and tidied[-1] == "•":
            tidied[-1] = f"• {line}"  # the bullet was on a line of its own
        else:
            tidied.append(line)
    return "\n".join(tidied)


def _has_text(text: str) -> bool:
    return len(re.sub(r"\s", "", text)) >= MIN_TEXT_CHARACTERS


# --- Photos ----------------------------------------------------------------

# In points. Smaller pictures are icons, and wider ones are logos or lines.
_SMALLEST_PHOTO = 45
_LARGEST_PHOTO = 300


def _is_photo(width: float, height: float) -> bool:
    return (
        _SMALLEST_PHOTO <= min(width, height)
        and max(width, height) <= _LARGEST_PHOTO
        and 0.5 <= width / height <= 1.5
    )


# --- PDF -------------------------------------------------------------------

# Words whose bottom edges are this close, in points, are on the same line.
ROW_TOLERANCE = 3
# Text side by side for fewer rows than this is a heading or contact block.
MIN_COLUMN_ROWS = 6
# A shorter block with text on both sides of every row is a list of pairs,
# such as "Tools: Excel", which reads better across than down.
MAX_PAIR_ROWS = 12


def _read_pdf(data: bytes) -> Extraction:
    try:
        pdf = pdfplumber.open(BytesIO(data), raise_unicode_errors=False)
    except PdfminerException as error:
        if error.args and isinstance(error.args[0], PDFEncryptionError):
            raise ExtractError(
                422, "This PDF is password-protected. Save a copy without a password."
            ) from None
        raise

    lines: list[str] = []
    with_columns: list[int] = []
    with_tables: list[int] = []
    without_text: list[int] = []
    has_picture = False

    with pdf:
        for page in pdf.pages:
            # Some programs fake bold by printing each letter twice.
            words = page.dedupe_chars().extract_words(x_tolerance_ratio=0.15)
            words += _drawn_bullets(words, page.curves + page.rects)
            page_lines, has_columns = _in_reading_order(_rows(words))
            lines += page_lines

            if has_columns:
                with_columns.append(page.page_number)
            if any(_is_real_table(table.extract()) for table in page.find_tables()):
                with_tables.append(page.page_number)
            if not _has_text("".join(page_lines)) and (page.images or page.curves):
                without_text.append(page.page_number)
            has_picture = has_picture or any(
                _is_photo(image["width"], image["height"]) for image in page.images
            )
            page.close()

    result = Extraction(_tidy(lines), has_picture=has_picture)
    if not _has_text(result.text):
        result.warn(
            NO_TEXT,
            "This PDF has no readable text. It is probably a scan or a picture. "
            "Save your CV as a PDF from Word or another editor instead.",
        )
        return result

    if without_text:
        result.warn(
            NO_TEXT,
            f"No readable text was found on {_pages(without_text)}. "
            "Anything shown there is probably a picture, so it was not read.",
        )
    if with_columns:
        result.warn(
            COLUMNS,
            f"Text is laid out side by side on {_pages(with_columns)}. "
            "Check the reading order, because some ATS software mixes columns together.",
        )
    if with_tables:
        result.warn(
            TABLE,
            f"There is a table on {_pages(with_tables)}. "
            "Some ATS software cannot read tables properly.",
        )
    if _UNREADABLE in result.text:
        result.warn(
            UNREADABLE_CHARACTERS,
            f"Some characters could not be read and are shown as {_UNREADABLE}. "
            "Try a different font, or save the PDF again.",
        )
    return result


def _pages(numbers: list[int]) -> str:
    if len(numbers) == 1:
        return f"page {numbers[0]}"
    return f"pages {', '.join(map(str, numbers[:-1]))} and {numbers[-1]}"


def _is_real_table(cells: list[list[str | None]]) -> bool:
    """Ignore boxes and lines that are only decoration."""
    filled = [sum(bool(cell and cell.strip()) for cell in row) for row in cells]
    return sum(count >= 2 for count in filled) >= 2


def _drawn_bullets(words: list[dict], shapes: list[dict]) -> list[dict]:
    """Find bullets drawn as small shapes, as Chrome does when it saves a PDF.

    A bullet stands alone just before a word. Dots in a row, such as a skill
    rating, and dots between two words are left out.
    """
    if not words:
        return []
    height = median(word["bottom"] - word["top"] for word in words)
    dots = {
        (round(shape["x0"]), round(shape["top"])): shape
        for shape in shapes
        if 0.1 * height <= shape["width"] <= 0.6 * height
        and abs(shape["width"] - shape["height"]) <= 0.1 * height
    }.values()

    bullets = []
    for dot in dots:
        middle = (dot["top"] + dot["bottom"]) / 2
        near = [
            item
            for item in [*words, *dots]
            if item is not dot
            and item["top"] <= middle <= item["bottom"]
            and item["x0"] - dot["x1"] <= 1.5 * height
            and dot["x0"] - item["x1"] <= 1.5 * height
        ]
        if near and all("text" in item and item["x0"] >= dot["x1"] for item in near):
            word = min(near, key=lambda item: item["x0"])
            bullets.append(
                {
                    "text": "•",
                    "x0": dot["x0"],
                    "x1": dot["x1"],
                    "top": word["top"],
                    "bottom": word["bottom"],
                }
            )
    return bullets


def _rows(words: list[dict]) -> list[list[dict]]:
    """Group words into lines, from top to bottom and left to right."""
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda word: word["bottom"]):
        if rows and word["bottom"] - rows[-1][0]["bottom"] <= ROW_TOLERANCE:
            rows[-1].append(word)
        else:
            rows.append([word])
    return [sorted(row, key=lambda word: word["x0"]) for row in rows]


def _in_reading_order(rows: list[list[dict]]) -> tuple[list[str], bool]:
    """Return lines of text and whether any were side by side in columns."""
    block = _find_columns(rows)
    if block is None:
        return [" ".join(word["text"] for word in row) for row in rows], False

    start, end, gutter, is_pairs = block
    if is_pairs:
        middle = [" ".join(word["text"] for word in row) for row in rows[start:end]]
    else:
        inside = [word for row in rows[start:end] for word in row]
        left = [word for word in inside if _centre(word) < gutter]
        right = [word for word in inside if _centre(word) >= gutter]
        # Each side may contain columns of its own.
        middle = _in_reading_order(_rows(left))[0] + _in_reading_order(_rows(right))[0]

    before = _in_reading_order(rows[:start])[0]
    after = _in_reading_order(rows[end:])[0]
    return before + middle + after, True


def _centre(word: dict) -> float:
    return (word["x0"] + word["x1"]) / 2


def _find_columns(rows: list[list[dict]]) -> tuple[int, int, float, bool] | None:
    """Find the tallest block of rows with an empty strip down the middle.

    Returns the first row, the row after the last, the position of the strip,
    and whether the block is a list of pairs.
    """
    if len(rows) < MIN_COLUMN_ROWS:
        return None

    words = [word for row in rows for word in row]
    height = median(word["bottom"] - word["top"] for word in words)
    left_edge = min(word["x0"] for word in words)
    width = max(word["x1"] for word in words) - left_edge
    pieces = [_split_at_wide_gaps(row, 0.8 * height) for row in rows]

    best: tuple[int, int] | None = None
    gutters: list[float] = []
    for percent in range(15, 86):
        x = left_edge + width * percent / 100
        for start, end in _runs_not_crossing(pieces, x):
            if not _is_column_block(rows[start:end], pieces[start:end], x, height):
                continue
            if best is None or end - start > best[1] - best[0]:
                best, gutters = (start, end), [x]
            elif best == (start, end):
                gutters.append(x)

    if best is None:
        return None
    start, end = best
    gutter = gutters[len(gutters) // 2]
    both_sides = sum(
        row[0][0] < gutter and row[-1][1] > gutter for row in pieces[start:end]
    )
    is_pairs = end - start < MAX_PAIR_ROWS and both_sides >= 0.9 * (end - start)
    return start, end, gutter, is_pairs


def _split_at_wide_gaps(row: list[dict], gap: float) -> list[tuple[float, float]]:
    """Return the start and end of each stretch of text in a row."""
    pieces = [(row[0]["x0"], row[0]["x1"])]
    for word in row[1:]:
        start, end = pieces[-1]
        if word["x0"] - end > gap:
            pieces.append((word["x0"], word["x1"]))
        else:
            pieces[-1] = (start, max(end, word["x1"]))
    return pieces


def _runs_not_crossing(pieces, x: float) -> list[tuple[int, int]]:
    """Find stretches of rows where no text passes over the position x."""
    runs = []
    start = 0
    for index, row in enumerate(pieces):
        if any(left < x < right for left, right in row):
            runs.append((start, index))
            start = index + 1
    runs.append((start, len(pieces)))
    return [(start, end) for start, end in runs if end - start >= MIN_COLUMN_ROWS]


def _is_column_block(rows, pieces, x: float, height: float) -> bool:
    """Tell real columns from dates or places lined up beside job titles.

    Both sides of a real column block are mostly unbroken lines of text. Dates
    beside job titles have several lines of bullets between them.
    """
    for on_this_side in (lambda p: p[1] <= x, lambda p: p[0] >= x):
        bottoms = [
            row[0]["bottom"]
            for row, row_pieces in zip(rows, pieces)
            if any(on_this_side(piece) for piece in row_pieces)
        ]
        if len(bottoms) < MIN_COLUMN_ROWS:
            return False
        if median(b - a for a, b in zip(bottoms, bottoms[1:])) > 2 * height:
            return False
    return True


# --- Word ------------------------------------------------------------------

_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
# Deleted text, second copies of text boxes, and settings are not CV text.
_SKIP = {qn("w:del"), qn("w:moveFrom"), qn("w:pPr"), qn("w:rPr"), f"{_MC}Fallback"}
_WRAPPERS = {
    qn("w:sdt"),
    qn("w:sdtContent"),
    qn("w:ins"),
    qn("w:moveTo"),
    qn("w:customXml"),
    qn("w:smartTag"),
}
_PARAGRAPH = qn("w:p")
_TABLE = qn("w:tbl")
_BOX = qn("w:txbxContent")
_VAL = qn("w:val")
_EMU_PER_POINT = 12_700  # the unit that Word uses for pictures


_FLAT_WORD = b"http://schemas.microsoft.com/office/2006/xmlPackage"


def _read_open_document(data: bytes) -> Extraction:
    """Read a document that is open in Word.

    Word gives its add-ins a single XML text with all the parts of a .docx file.
    Putting them in a .docx in memory means that both are read the same way.
    """
    types = ['<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">']
    package = BytesIO()
    with zipfile.ZipFile(package, "w") as docx_file:
        for part in _parse(data):
            name = part.get(f"{{{_FLAT_WORD.decode()}}}name")
            kind = part.get(f"{{{_FLAT_WORD.decode()}}}contentType")
            types.append(f"<Override PartName={quoteattr(name)} ContentType={quoteattr(kind)}/>")
            content = part[0]
            # Pictures have no text, so their data is left out.
            is_xml = etree.QName(content).localname == "xmlData"
            docx_file.writestr(name.lstrip("/"), etree.tostring(content[0]) if is_xml else b"")
        docx_file.writestr("[Content_Types].xml", "".join([*types, "</Types>"]))
    return _read_docx(package.getvalue())


def _parse(xml: bytes) -> etree._Element:
    return etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True))


def _without_dead_links(data: bytes) -> bytes:
    """Remove links to parts that are not in the file, because python-docx stops at them.

    Word leaves these behind, often to a part called "NULL", for example when a
    picture is lost.
    """
    with zipfile.ZipFile(BytesIO(data)) as package:
        names = set(package.namelist())
        repaired = {}
        for name in names:
            if not name.endswith(".rels"):
                continue
            links = _parse(package.read(name))
            folder = "/" + name.rpartition("_rels/")[0].rstrip("/")
            for link in links.findall("{*}Relationship"):
                if link.get("TargetMode") == "External":
                    continue
                if PackURI.from_rel_ref(folder, link.get("Target")).membername not in names:
                    links.remove(link)
                    repaired[name] = links
        if not repaired:
            return data

        result = BytesIO()
        with zipfile.ZipFile(result, "w") as new:
            for name in names:
                is_repaired = name in repaired
                new.writestr(name, etree.tostring(repaired[name]) if is_repaired else package.read(name))
        return result.getvalue()


def _read_docx(data: bytes) -> Extraction:
    with zipfile.ZipFile(BytesIO(data)) as package:
        if not any(name.startswith("word/") for name in package.namelist()):
            raise ExtractError(415, "This is not a PDF or a Word (.docx) file.")
        if sum(item.file_size for item in package.infolist()) > MAX_UNPACKED_BYTES:
            raise ExtractError(413, "This Word file is too large to read.")

    document = docx.Document(BytesIO(_without_dead_links(data)))
    reader = _WordReader(document)
    result = Extraction(_mark_paragraphs(_tidy(reader.read())), has_picture=reader.has_photo())

    if not _has_text(result.text):
        result.warn(
            NO_TEXT,
            "This Word file has no readable text. If your CV is a picture, "
            "type it out as normal text instead.",
        )
        return result

    if _has_word_columns(document):
        result.warn(
            COLUMNS,
            "This document uses columns. "
            "Check the reading order, because some ATS software mixes columns together.",
        )
    if reader.found_table:
        result.warn(
            TABLE,
            "This document contains a table. Some ATS software cannot read tables properly.",
        )
    if reader.found_text_box:
        result.warn(
            TEXT_BOX,
            "This document contains text boxes. Check the reading order, "
            "because some ATS software skips text boxes completely.",
        )
    return result


def _mark_paragraphs(text: str) -> str:
    """Show where each list of bullets ends, because Word does not split lines as a PDF does.

    A line that was pasted after a bullet without its mark is a bullet as well.
    Before anything else, there is an empty line.
    """
    lines = text.split("\n")
    marked: list[str] = []
    after_bullet = False
    for line, following in zip(lines, [*lines[1:], ""]):
        if line.startswith("• "):
            after_bullet = True
        elif after_bullet and looks_like_bullet(line, following):
            line = f"• {line}"
        elif after_bullet and not line[:1].islower():
            marked.append("")
            after_bullet = False
        marked.append(line)
    return "\n".join(marked)


class _WordReader:
    """Reads text in document order, including parts python-docx leaves out."""

    def __init__(self, document):
        self.document = document
        self.found_table = False
        self.found_text_box = False
        self._bullet_levels = _bullet_levels(document)
        self._styles = {
            style.get(qn("w:styleId")): style
            for style in document.styles.element.iter(qn("w:style"))
        }

    def read(self) -> list[str]:
        headers, footers = self._headers_and_footers()
        return headers + self._blocks(self.document.element.body) + footers

    def has_photo(self) -> bool:
        """Look for a picture in the text or in a header."""
        headers = [section.header._element for section in self.document.sections]
        sizes = [
            size
            for container in (self.document.element.body, *headers)
            for size in container.iter(qn("wp:extent"))
            if next(size.getparent().iter(qn("pic:pic")), None) is not None
        ]
        return any(
            _is_photo(int(size.get("cx")) / _EMU_PER_POINT, int(size.get("cy")) / _EMU_PER_POINT)
            for size in sizes
        )

    def _headers_and_footers(self) -> tuple[list[str], list[str]]:
        even_pages = self.document.settings.odd_and_even_pages_header_footer
        found: tuple[list[list[str]], list[list[str]]] = ([], [])
        for section in self.document.sections:
            pairs = [(section.header, section.footer)]
            if section.different_first_page_header_footer:
                pairs.insert(0, (section.first_page_header, section.first_page_footer))
            if even_pages:
                pairs.append((section.even_page_header, section.even_page_footer))
            for pair in pairs:
                for part, seen in zip(pair, found):
                    if part.is_linked_to_previous:
                        continue  # it repeats the one before, or does not exist
                    lines = self._blocks(part._element)
                    if lines not in seen:
                        seen.append(lines)
        headers, footers = ([line for part in seen for line in part] for seen in found)
        return headers, footers

    def _blocks(self, container) -> list[str]:
        lines: list[str] = []
        for block in _children(container, {_PARAGRAPH, _TABLE}):
            if block.tag == _TABLE:
                lines += self._table(block)
                continue
            text = [line for line in "".join(_inline_text(block)).split("\n") if line.strip()]
            if text and self._is_bullet(block):
                # Shift+Enter starts a new line in the same bullet.
                text = [f"• {' '.join(text)}"]
            lines += text
            for box in _text_boxes(block):
                box_lines = self._blocks(box)
                self.found_text_box = self.found_text_box or bool(box_lines)
                lines += box_lines
        return lines

    def _table(self, table) -> list[str]:
        lines: list[str] = []
        for row in _children(table, {qn("w:tr")}):
            cells = [self._blocks(cell) for cell in _children(row, {qn("w:tc")})]
            cells = [cell for cell in cells if cell]
            if len(cells) >= 2:
                self.found_table = True
            if all(len(cell) == 1 for cell in cells):
                lines.append(" ".join(cell[0] for cell in cells))
            else:
                lines += [line for cell in cells for line in cell]
        return lines

    def _is_bullet(self, paragraph) -> bool:
        """Word draws list bullets itself, so they are not part of the text."""
        properties = paragraph.find(qn("w:pPr"))
        if properties is None:
            return False
        numbering = properties.find(qn("w:numPr"))
        style = properties.find(qn("w:pStyle"))
        style_id = style.get(_VAL) if style is not None else None

        visited = set()
        while numbering is None and style_id in self._styles and style_id not in visited:
            visited.add(style_id)
            definition = self._styles[style_id]
            numbering = definition.find(f"{qn('w:pPr')}/{qn('w:numPr')}")
            based_on = definition.find(qn("w:basedOn"))
            style_id = based_on.get(_VAL) if based_on is not None else None

        if numbering is None:
            return False
        number = numbering.find(qn("w:numId"))
        level = numbering.find(qn("w:ilvl"))
        return (
            number is not None
            and (number.get(_VAL), level.get(_VAL) if level is not None else "0")
            in self._bullet_levels
        )


def _bullet_levels(document) -> set[tuple[str, str]]:
    """List the numbering styles and levels that show a bullet, not a number."""
    numbering = next(
        (
            relation.target_part.element
            for relation in document.part.rels.values()
            if relation.reltype == RELATIONSHIP_TYPE.NUMBERING and not relation.is_external
        ),
        None,
    )
    if numbering is None:
        return set()

    bullets: dict[str, set[str]] = {}
    for definition in numbering.iter(qn("w:abstractNum")):
        bullets[definition.get(qn("w:abstractNumId"))] = {
            level.get(qn("w:ilvl"))
            for level in definition.iter(qn("w:lvl"))
            if (style := level.find(qn("w:numFmt"))) is not None and style.get(_VAL) == "bullet"
        }
    return {
        (number.get(qn("w:numId")), level)
        for number in numbering.iter(qn("w:num"))
        if (link := number.find(qn("w:abstractNumId"))) is not None
        for level in bullets.get(link.get(_VAL), ())
    }


def _is_empty_control(node) -> bool:
    """True for a form field that still shows its "Click to enter text" prompt."""
    return node.tag == qn("w:sdt") and (
        node.find(f"{qn('w:sdtPr')}/{qn('w:showingPlcHdr')}") is not None
    )


def _children(node, tags: set[str]):
    """Yield children with these tags, looking inside wrappers but no deeper."""
    for child in node:
        if child.tag in tags:
            yield child
        elif child.tag in _WRAPPERS and not _is_empty_control(child):
            yield from _children(child, tags)


def _inline_text(node):
    for child in node:
        if child.tag in _SKIP or child.tag == _BOX or _is_empty_control(child):
            continue
        if child.tag == qn("w:t"):
            yield child.text or ""
        elif child.tag == qn("w:tab"):
            yield " "
        elif child.tag in (qn("w:br"), qn("w:cr")):
            yield "\n"
        elif child.tag == qn("w:noBreakHyphen"):
            yield "-"
        else:
            yield from _inline_text(child)


def _text_boxes(node):
    for child in node:
        if child.tag == _BOX:
            yield child
        elif child.tag not in _SKIP:
            yield from _text_boxes(child)


def _has_word_columns(document) -> bool:
    for section in document.element.body.iter(qn("w:sectPr")):
        if section.getparent().tag == qn("w:sectPrChange"):
            continue  # the layout before a tracked change
        columns = section.find(qn("w:cols"))
        if columns is not None and int(columns.get(qn("w:num"), "1")) >= 2:
            return True
    return False


# --- Checking a file by hand -----------------------------------------------


def _main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 2:
        print("Usage: python -m server.extract <your PDF or DOCX file>")
        return 2
    try:
        result = extract(Path(sys.argv[1]).read_bytes())
    except OSError as error:
        print(f"Could not open the file: {error.strerror}")
        return 1
    except ExtractError as error:
        print(error.message)
        return 1

    print(result.text)
    print("\n--- Warnings ---")
    for warning in result.warnings:
        print(f"- {warning['message']}")
    if not result.warnings:
        print("None")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
