"""What every parser returns, and the builder that they share."""

from bisect import bisect_right
from dataclasses import dataclass
from typing import Protocol

# A long novel has about 3 million characters.
MAX_CHARACTERS = 10_000_000
MAX_TITLE_LENGTH = 200


class ParseError(Exception):
    """The file cannot be read. The message is safe to show to the user."""


@dataclass(frozen=True)
class Heading:
    offset: int  # where it starts in the document's text
    end: int
    level: int  # 1 is the highest in most files; Word's "Title" is 0
    title: str


@dataclass(frozen=True)
class ParsedDocument:
    """A file as one string, with the places where headings and pages start.

    Keeping positions beside the text, instead of splitting it up, lets a chunker
    work on plain text without knowing about file formats.
    """

    text: str
    headings: tuple[Heading, ...] = ()
    page_starts: tuple[int, ...] = ()  # empty when the format has no fixed pages
    # What the header and footer of each page say, such as the sender of a letter.
    page_labels: tuple[str, ...] = ()

    def page_at(self, offset: int) -> int | None:
        """The page of a position in the text, counted from 1."""
        return bisect_right(self.page_starts, offset) or None

    def label_at(self, offset: int) -> str:
        """The page label at a position in the text. Empty if there is none."""
        page = self.page_at(offset)
        return self.page_labels[page - 1] if page and self.page_labels else ""


class Parser(Protocol):
    def parse(self, data: bytes) -> ParsedDocument: ...


class DocumentBuilder:
    """Collects text in reading order and keeps track of the positions."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._length = 0
        self._headings: list[Heading] = []
        self._page_starts: list[int] = []
        self._page_labels: list[str] = []
        self._after_heading = False

    def start_page(self, label: str = "") -> None:
        self._page_starts.append(self._length)
        self._page_labels.append(_clean(label))

    def add(self, text: str, *, separator: str = "\n\n") -> None:
        """Add text. The separator goes before it, except at the start or after a heading."""
        text = _clean(text)
        if not text:
            return
        # A heading stays on the line above its text, so no chunker parts them.
        self._append(text, "\n" if self._after_heading else separator)
        self._after_heading = False

    def add_heading(self, level: int, title: str, text: str | None = None) -> None:
        """Add a heading. `text` is how it reads in the file, if not just the title."""
        title = " ".join(_clean(title).split())[:MAX_TITLE_LENGTH]
        text = _clean(title if text is None else text)
        if not title or not text:
            return
        self._append(text, "\n" if self._after_heading else "\n\n")
        self._headings.append(Heading(self._length - len(text), self._length, level, title))
        self._after_heading = True

    def build(self, *, if_empty: str = "The file contains no text.") -> ParsedDocument:
        if not self._parts:
            raise ParseError(if_empty)
        return ParsedDocument(
            "".join(self._parts),
            tuple(self._headings),
            tuple(self._page_starts),
            tuple(self._page_labels),
        )

    def _append(self, text: str, separator: str) -> None:
        if self._parts:
            text = separator + text
        self._parts.append(text)
        self._length += len(text)
        if self._length > MAX_CHARACTERS:
            raise ParseError(f"The file has more than {MAX_CHARACTERS:,} characters of text.")


def _clean(text: str) -> str:
    """Remove what Postgres cannot store, and blank lines at either end."""
    text = text.replace("\x00", "").encode("utf-8", "replace").decode()
    return text.strip("\n") if text.strip() else ""
