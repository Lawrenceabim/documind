"""Turns uploaded files into text, and remembers where pages and headings start.

Uploads are untrusted, so production code calls `rag.parsing.sandbox.parse_isolated`,
which runs the parser in a separate process (ADR 0007).
"""

from pathlib import PurePath

from .document import ParsedDocument, ParseError, Parser

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "ParseError",
    "ParsedDocument",
    "Parser",
    "content_matches",
    "is_supported",
    "parser_for",
]

SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".md", ".txt")


def _extension(filename: str) -> str:
    return PurePath(filename).suffix.lower()


def is_supported(filename: str) -> bool:
    return _extension(filename) in SUPPORTED_EXTENSIONS


def content_matches(filename: str, start: bytes) -> bool:
    """Whether a file's first kilobyte fits its extension. Plain text has no signature."""
    match _extension(filename):
        case ".pdf":
            return b"%PDF-" in start  # some programs write a few bytes before it
        case ".docx":
            return start.startswith(b"PK\x03\x04")  # a Word file is a ZIP archive
        case _:
            return True


def parser_for(filename: str) -> Parser:
    # Imported on use: the API only needs the checks above, not the parsing libraries.
    match _extension(filename):
        case ".pdf":
            from .pdf import PdfParser

            return PdfParser()
        case ".docx":
            from .word import WordParser

            return WordParser()
        case ".md":
            from .markdown import MarkdownParser

            return MarkdownParser()
        case ".txt":
            from .text import TextParser

            return TextParser()
        case _:
            raise ParseError("This file type is not supported.")
