"""Splits text into passages small enough to search and quote."""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import NamedTuple, Protocol

from .parsing import ParsedDocument


class Span(NamedTuple):
    """Where a chunk is in the text. It neither starts nor ends with white space."""

    start: int
    end: int


class Chunker(Protocol):
    def split(self, text: str) -> list[Span]: ...


@dataclass(frozen=True)
class Chunk:
    """A passage, and where a reader can find it in the original file."""

    text: str
    start: int  # where the text starts in the parsed document
    section_path: tuple[str, ...]  # headings above it, outermost first
    page_start: int | None  # counted from 1; None when the format has no pages
    page_end: int | None
    page_label: str = ""  # what the page's header and footer say

    @property
    def context(self) -> str:
        """What the passage may not say itself: its headings and the page's label.

        "Premium: 64 euros" can only be found if search knows whose premium it is.
        """
        return " > ".join(filter(None, (*self.section_path, self.page_label)))


def chunk_document(document: ParsedDocument, chunker: Chunker) -> list[Chunk]:
    """Split a document so that no chunk crosses into another section."""

    return [
        Chunk(
            text=document.text[start + span.start : start + span.end],
            start=start + span.start,
            section_path=path,
            page_start=document.page_at(start + span.start),
            page_end=document.page_at(start + span.end - 1),
            page_label=document.label_at(start + span.start),
        )
        for start, end, path in _sections(document)
        for span in chunker.split(document.text[start:end])
    ]


def _sections(document: ParsedDocument) -> Iterator[tuple[int, int, tuple[str, ...]]]:
    """Yield the start, end and heading path of each section.

    Headings directly below each other, such as a title and the first chapter, open
    one section together. Otherwise the title would become a passage of its own.
    """
    start, text_from = 0, 0
    path: list[tuple[int, str]] = []
    for heading in document.headings:
        if document.text[text_from : heading.offset].strip():
            yield start, heading.offset, tuple(title for _, title in path)
            start = heading.offset
        while path and path[-1][0] >= heading.level:
            path.pop()
        path.append((heading.level, heading.title))
        text_from = heading.end
    yield start, len(document.text), tuple(title for _, title in path)


def _trim(text: str, start: int, end: int) -> Span | None:
    """Leave out white space at both ends. None if nothing else is there."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return Span(start, end) if start < end else None


# The gap after a sentence, or after an item of a list. A small letter after it means that
# the dot belongs to an abbreviation, as in "approx. five". A colon does not count: what
# follows belongs to it, as in "Start date: 1 May".
_SENTENCE_GAP = re.compile(r"(?<=[.!?;])[\"'’”)\]]*\s+(?![a-z\s])")  # noqa: RUF001 - curly quotes


@dataclass(frozen=True)
class OverlappingChunker:
    """Chunks of limited size that end at a natural break where there is one.

    Neighbouring chunks overlap where that repeats whole sentences, or where a sentence
    had to be cut. Sizes are in characters.
    """

    max_chars: int = 1000
    overlap: int = 150

    def __post_init__(self) -> None:
        # A chunk is at least half full, so this guarantees each step moves forward.
        if not 0 <= self.overlap < self.max_chars // 2:
            raise ValueError("overlap must be at least 0 and less than half of max_chars")

    def split(self, text: str) -> list[Span]:
        chunks: list[Span] = []
        start = 0
        while start < len(text):
            end = self._end_of_chunk(text, start)
            if chunk := _trim(text, start, end):
                chunks.append(chunk)
            if end == len(text):
                break
            start = self._start_of_next(text, end)
        return chunks

    def _end_of_chunk(self, text: str, start: int) -> int:
        limit = start + self.max_chars
        if limit >= len(text):
            return len(text)
        earliest = start + self.max_chars // 2
        paragraph = text.rfind("\n\n", earliest, limit)
        if paragraph != -1:
            return paragraph + 2
        if sentences := self._sentence_starts(text, earliest, limit):
            return sentences[-1]
        for separator in ("\n", " "):
            position = text.rfind(separator, earliest, limit)
            if position != -1:
                return position + 1
        return limit

    def _start_of_next(self, text: str, end: int) -> int:
        """Go back to repeat some text, but do not start inside a sentence without need."""
        earliest = end - self.overlap
        if sentences := self._sentence_starts(text, earliest, end):
            return sentences[0]  # `end` itself if no other sentence starts here
        # Without sentences this can be a list or a form, where each line stands on its own.
        line = text.find("\n", earliest, end - 1)
        if line != -1:
            return line + 1
        if earliest == 0 or text[earliest - 1].isspace():
            return earliest
        for position in range(earliest, end):
            if text[position].isspace():
                return position + 1
        return earliest

    def _sentence_starts(self, text: str, start: int, end: int) -> list[int]:
        # One character more on each side, because the pattern looks around the gap.
        gaps = _SENTENCE_GAP.finditer(text, max(start - 1, 0), min(end + 1, len(text)))
        return [gap.end() for gap in gaps if start <= gap.end() <= end]


@dataclass(frozen=True)
class ParagraphChunker:
    """One chunk per paragraph, so that each vector describes a single topic.

    Paragraphs are separated by blank lines. A heading on its own joins the text
    below it. Paragraphs over the limit are cut into overlapping chunks.
    """

    max_chars: int = 600
    overlap: int = 90

    def split(self, text: str) -> list[Span]:
        cutter = OverlappingChunker(self.max_chars, self.overlap)
        return [
            Span(block.start + part.start, block.start + part.end)
            for block in self._blocks(text)
            for part in cutter.split(text[block.start : block.end])
        ]

    def _blocks(self, text: str) -> Iterator[Span]:
        start = paragraph_start = 0
        # The empty match at the end closes the last paragraph.
        for gap in re.finditer(r"\n\s*\n|\Z", text):
            paragraph = text[paragraph_start : gap.start()]
            paragraph_start = gap.end()
            is_last = gap.end() == len(text)
            too_long = gap.start() - start >= self.max_chars
            if is_last or too_long or not self._is_heading(paragraph):
                if block := _trim(text, start, gap.start()):
                    yield block
                start = gap.end()

    def _is_heading(self, paragraph: str) -> bool:
        """A short single line that does not end like a sentence."""
        line = paragraph.strip()
        return len(line) < 80 and "\n" not in line and not line.endswith((".", "!", "?"))


@dataclass(frozen=True)
class TokenWindowChunker:
    """Chunks of a fixed number of tokens, wherever paragraphs and sentences end.

    This is the common baseline to compare `ParagraphChunker` with. Tokens are the word
    pieces that the embedding model reads, so a chunk fills the model's input without
    being cut off. Words stay whole, and neighbouring chunks overlap.
    """

    # Returns how many tokens each word has. It must be the embedding model's count.
    count_tokens: Callable[[Sequence[str]], list[int]]
    max_tokens: int = 254  # the model reads 256, and adds one at each end
    overlap: int = 50

    def __post_init__(self) -> None:
        if not 0 <= self.overlap < self.max_tokens // 2:
            raise ValueError("overlap must be at least 0 and less than half of max_tokens")

    def split(self, text: str) -> list[Span]:
        # Cutting text without spaces every 50 characters keeps each piece far below
        # max_tokens, because a character is at most one token.
        words = [Span(*match.span()) for match in re.finditer(r"\S{1,50}", text)]
        tokens = self.count_tokens([text[word.start : word.end] for word in words])
        chunks: list[Span] = []
        first = 0
        while first < len(words):
            end, size = first, 0
            while end < len(words) and size + tokens[end] <= self.max_tokens:
                size += tokens[end]
                end += 1
            end = max(end, first + 1)  # always move on, even if one piece is over the limit
            chunks.append(Span(words[first].start, words[end - 1].end))
            if end == len(words):
                break
            # Step back over the words that the next chunk repeats.
            following, repeated = end, 0
            while following - 1 > first and repeated + tokens[following - 1] <= self.overlap:
                following -= 1
                repeated += tokens[following]
            first = following
        return chunks
