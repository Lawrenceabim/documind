"""PDF files. Pages come from the file, headings from its bookmarks."""

import io
import re
import textwrap
from collections import defaultdict
from collections.abc import Iterator
from typing import Any, NamedTuple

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

# A letterhead with bank details and directors can be long.
_MAX_REPEATED = 12
_NUMBER = re.compile(r"[0-9]{1,9}")
_MAX_LABEL = 120


class _Page(NamedTuple):
    body: list[str]
    new_repeated: list[str]  # header and footer lines that no page before had
    label: str  # the start of its header and footer


class PdfParser:
    def parse(self, data: bytes) -> ParsedDocument:
        reader = PdfReader(io.BytesIO(data))
        # Many PDFs are encrypted with an empty password, only to restrict printing.
        if reader.is_encrypted and not reader.decrypt(""):
            raise ParseError("This PDF has a password. Save a copy without one.")
        if len(reader.pages) > MAX_PAGES:
            raise ParseError(f"The PDF has more than {MAX_PAGES:,} pages.")

        bookmarks = _bookmarks_by_page(reader)
        pages = []
        for page in reader.pages:
            text = page.extract_text().translate(_LIGATURES)
            text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
            text = _BROKEN_WORD.sub("", text)
            pages.append(text.split("\n") if text else [])

        builder = DocumentBuilder()
        runs_on = False
        for number, page_parts in enumerate(_split_off_repeated(pages)):
            text = "\n".join(page_parts.body).strip()
            builder.start_page(page_parts.label)
            # Also a footer goes first, so that the body can run on to the next page.
            if page_parts.new_repeated:
                builder.add("\n".join(page_parts.new_repeated))
                runs_on = False
            _add_page(builder, text, bookmarks[number], "\n" if runs_on else "\n\n")
            if text:
                runs_on = _runs_on(page_parts.body)
        return builder.build(
            if_empty="No text was found in this PDF. Scanned pages are not supported yet."
        )


def _split_off_repeated(pages: list[list[str]]) -> Iterator[_Page]:
    """Split each page into header, body and footer. Only repeated lines are header or footer.

    A letterhead or page number says nothing about the text beside it. Left in, it ends up in
    the middle of passages and makes them match every search for the company's name. It is
    kept once, on the first page that has it, because it can be the answer to a question.
    Every page keeps a short version as its label.
    """
    for number, lines in enumerate(pages):
        # Left and right pages can differ, so look two pages away as well.
        before = [(n, pages[n]) for n in (number - 1, number - 2) if n >= 0]
        after = [(n, pages[n]) for n in (number + 1, number + 2) if n < len(pages)]

        def repeated(others: list[tuple[int, list[str]]], *, at_end: bool) -> int:
            return max(
                (_same_lines(lines, other, n - number, at_end=at_end) for n, other in others),  # noqa: B023
                default=0,
            )

        top, bottom = (repeated(before + after, at_end=end) for end in (False, True))
        if top + bottom >= len(lines):  # a copy of another page, not a header
            yield _Page(lines, [], "")
            continue
        seen_top, seen_bottom = (repeated(before, at_end=end) for end in (False, True))
        end = len(lines) - bottom
        yield _Page(
            body=lines[top:end],
            new_repeated=_with_words(lines[seen_top:top] + lines[end : len(lines) - seen_bottom]),
            label=textwrap.shorten(
                " ".join(_with_words(lines[:top] + lines[end:])), _MAX_LABEL, placeholder=""
            ),
        )


def _with_words(lines: list[str]) -> list[str]:
    """Leaves out lines with only a page number."""
    return [line for line in lines if re.search(r"[^\W\d]{3}", line)]


def _same_lines(lines: list[str], other: list[str], distance: int, *, at_end: bool) -> int:
    """How many lines at the start or end of a page are also on a page `distance` further on."""
    if at_end:
        lines, other = lines[::-1], other[::-1]
    count = 0
    for line, twin in zip(lines[:_MAX_REPEATED], other[:_MAX_REPEATED], strict=False):
        if line != twin and not _is_page_number(line, twin, distance):
            break
        count += 1
    return count


def _is_page_number(line: str, twin: str, distance: int) -> bool:
    """True if the only difference is a number that counts the pages."""
    if _NUMBER.sub("", line) != _NUMBER.sub("", twin):
        return False
    pairs = zip(_NUMBER.findall(line), _NUMBER.findall(twin), strict=False)
    return [int(b) - int(a) for a, b in pairs if a != b] == [distance]


def _runs_on(lines: list[str]) -> bool:
    """Whether the last paragraph seems to continue on the next page.

    Its last line then fills the width of the page and does not end a sentence. The last
    line of a list or a form is usually shorter.
    """
    last = lines[-1]
    return not last.endswith((".", "!", "?", ":")) and len(last) > 0.75 * max(map(len, lines))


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
