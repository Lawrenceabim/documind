"""Splits text into passages small enough to search and quote."""

from dataclasses import dataclass
from typing import Protocol


class Chunker(Protocol):
    def split(self, text: str) -> list[str]: ...


@dataclass(frozen=True)
class OverlappingChunker:
    """Fixed-size chunks that end at a natural break where there is one.

    Neighbouring chunks overlap, so a sentence cut at a boundary is still whole
    in one of them. Sizes are in characters.
    """

    max_chars: int = 1000
    overlap: int = 150

    def __post_init__(self) -> None:
        # A chunk is at least half full, so this guarantees each step moves forward.
        if not 0 <= self.overlap < self.max_chars // 2:
            raise ValueError("overlap must be at least 0 and less than half of max_chars")

    def split(self, text: str) -> list[str]:
        chunks: list[str] = []
        start = 0
        while start < len(text):
            end = self._end_of_chunk(text, start)
            if chunk := text[start:end].strip():
                chunks.append(chunk)
            if end == len(text):
                break
            start = self._start_of_word(text, end - self.overlap, end)
        return chunks

    def _end_of_chunk(self, text: str, start: int) -> int:
        limit = start + self.max_chars
        if limit >= len(text):
            return len(text)
        earliest = start + self.max_chars // 2
        for separator in ("\n\n", "\n", ". ", " "):
            position = text.rfind(separator, earliest, limit)
            if position != -1:
                return position + len(separator)
        return limit

    def _start_of_word(self, text: str, start: int, end: int) -> int:
        """Move forward to a word boundary, unless there is none before `end`."""
        if start == 0 or text[start - 1].isspace():
            return start
        for position in range(start, end):
            if text[position].isspace():
                return position + 1
        return start
