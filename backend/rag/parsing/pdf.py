"""PDF files. Pages come from the file, headings from its bookmarks."""

import io
import re
from collections import defaultdict
from collections.abc import Iterator
from typing import Any

from pypdf import PdfReader

from .document import DocumentBuilder, ParsedDocument, ParseError

MAX_PAGES = 2_000

# Fonts often draw these pairs as one symbol, which would hide "office" from search.
_LIGATURES = str.maketrans(
    {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
)

# A soft hyphen marks where a word was broken at the end of a line. German PDFs are full of
# them, and "unterneh-" and "merische" find nothing. Other hyphens stay, because they can
# belong to the word: "risk-based", "IT-Sicherheit".
_BROKEN_WORD = re.compile(r"\u00ad\s*\n\s*|\u00ad")


class PdfParser:
    def parse(self, data: bytes) -> ParsedDocument:
        reader = PdfReader(io.BytesIO(data))
        # Many PDFs are encrypted with an empty password, only to restrict printing.
        if reader.is_encrypted and not reader.decrypt(""):
            raise ParseError("This PDF has a password. Save a copy without one.")
        if len(reader.pages) > MAX_PAGES:
            raise ParseError(f"The PDF has more than {MAX_PAGES:,} pages.")

        bookmarks = _bookmarks_by_page(reader)
        builder = DocumentBuilder()
        ends_sentence = True
        for number, page in enumerate(reader.pages):
            text = page.extract_text().translate(_LIGATURES)
            text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
            text = _BROKEN_WORD.sub("", text)
            builder.start_page()
            # A paragraph can run on from the page before.
            _add_page(builder, text, bookmarks[number], "\n\n" if ends_sentence else "\n")
            if text:
                ends_sentence = text.endswith((".", "!", "?", ":"))
        return builder.build(
            if_empty="No text was found in this PDF. Scanned pages are not supported yet."
        )


def _add_page(
    builder: DocumentBuilder, text: str, bookmarks: list[tuple[int, str]], separator: str
) -> None:
    """Add a page, turning each line that repeats a bookmark's title into a heading.

    A bookmark whose title is not on its page is skipped: a passage without a section
    is better than one with the wrong section.
    """
    done = 0
    for level, title in bookmarks:
        # The title may be wrapped over several lines, or numbered on the page only.
        words = r"\s+".join(map(re.escape, title.split()))
        line = re.compile(rf"^(?:[\d.]+[ \t]+)?{words}[ \t]*$", re.MULTILINE | re.IGNORECASE)
        if match := line.search(text, done):
            builder.add(text[done : match.start()], separator=separator)
            builder.add_heading(level, title, match[0])
            done = match.end()
            separator = "\n\n"
    builder.add(text[done:], separator=separator)


def _bookmarks_by_page(reader: PdfReader) -> defaultdict[int, list[tuple[int, str]]]:
    pages: defaultdict[int, list[tuple[int, str]]] = defaultdict(list)
    try:
        for level, bookmark in _flatten(reader.outline):
            page = reader.get_destination_page_number(bookmark)
            title = (bookmark.title or "").translate(_LIGATURES)
            if page is not None and title.strip():
                pages[page].append((level, title))
    except Exception:
        # Broken bookmarks are common, and the text is still worth having without them.
        return defaultdict(list)
    return pages


def _flatten(outline: list[Any], level: int = 1) -> Iterator[tuple[int, Any]]:
    """pypdf nests the children of a bookmark in a list that follows it."""
    for item in outline:
        if isinstance(item, list):
            yield from _flatten(item, level + 1)
        else:
            yield level, item
