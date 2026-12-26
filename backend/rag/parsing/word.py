"""Word files. They have no page numbers: Word decides those when it shows the file."""

import io
import zipfile
from collections.abc import Iterator
from typing import Any

import docx
from docx.document import Document
from docx.oxml.ns import qn

from .document import DocumentBuilder, ParsedDocument, ParseError

# A .docx is a ZIP archive, and a few kilobytes can unpack to gigabytes.
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 5_000

_BREAKS = {qn("w:tab"): "\t", qn("w:br"): "\n", qn("w:cr"): "\n", qn("w:noBreakHyphen"): "-"}
# Old versions of moved text, and a second copy of text boxes for old Word versions.
_SKIPPED = {
    qn("w:del"),
    qn("w:moveFrom"),
    "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback",
}


class WordParser:
    def parse(self, data: bytes) -> ParsedDocument:
        _check_archive(data)
        document = docx.Document(io.BytesIO(data))
        levels = _heading_levels(document)
        builder = DocumentBuilder()
        after_list_item = False
        for block in _find(document.element.body, qn("w:p"), qn("w:tbl")):
            if block.tag == qn("w:tbl"):
                builder.add(_table_text(block))
                after_list_item = False
                continue
            text = _text(block).strip()
            if not text:
                continue
            level = levels.get(block.style or "")
            if level is not None:
                builder.add_heading(level, text)
                after_list_item = False
                continue
            # List items stay together in one paragraph.
            is_list_item = bool(block.xpath("./w:pPr/w:numPr")) or (block.style or "").startswith(
                "List"
            )
            both = is_list_item and after_list_item
            builder.add(text, separator="\n" if both else "\n\n")
            after_list_item = is_list_item
        return builder.build()


def _check_archive(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile:
        raise ParseError("This Word file is damaged and cannot be opened.") from None
    # The sizes are the file's own claim, but zipfile never unpacks more than claimed.
    if (
        len(entries) > MAX_ARCHIVE_ENTRIES
        or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES
    ):
        raise ParseError("This Word file is too large when unpacked.")


def _heading_levels(document: Document) -> dict[str, int]:
    """Map each heading style's id to its level, including styles based on a heading."""
    levels: dict[str, int] = {}
    for style in document.styles.element.style_lst:
        ancestor, seen = style, set[str]()
        while ancestor is not None and ancestor.styleId not in seen:
            seen.add(ancestor.styleId)
            # Word keeps the English name in the file, whatever language it runs in.
            name = (ancestor.name_val or "").lower()
            if name == "title":
                levels[style.styleId] = 0
                break
            prefix, _, number = name.partition(" ")
            if prefix == "heading" and number.isdecimal():
                levels[style.styleId] = int(number)
                break
            ancestor = ancestor.base_style
    return levels


def _find(parent: Any, *tags: str) -> Iterator[Any]:
    """The nearest elements with these tags, in reading order.

    They are not always direct children: content controls add a level in between.
    """
    for child in parent:
        if child.tag in tags:
            yield child
        elif isinstance(child.tag, str) and child.tag not in _SKIPPED:
            yield from _find(child, *tags)


def _text(element: Any) -> str:
    """All visible text in an element.

    python-docx has `Paragraph.text`, but that silently leaves out tracked insertions,
    content controls and text boxes.
    """
    parts: list[str] = []
    for child in element:
        if child.tag == qn("w:t"):
            parts.append(child.text or "")
        elif child.tag in _BREAKS:
            parts.append(_BREAKS[child.tag])
        elif child.tag == qn("w:p"):  # inside a text box or a table cell
            parts.append(_text(child) + "\n")
        elif isinstance(child.tag, str) and child.tag not in _SKIPPED:
            parts.append(_text(child))
    return "".join(parts)


def _table_text(table: Any) -> str:
    """One line per row, so a value stays next to the name of its row."""
    rows = []
    for row in _find(table, qn("w:tr")):
        cells = [" ".join(_text(cell).split()) for cell in _find(row, qn("w:tc"))]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)
