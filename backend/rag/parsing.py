"""Turns uploaded bytes into plain text."""

import codecs
from pathlib import PurePath
from typing import Protocol


class ParseError(Exception):
    """The file cannot be read. The message is safe to show to the user."""


class Parser(Protocol):
    def parse(self, data: bytes) -> str: ...


class TextParser:
    """Reads plain text files, including the encodings Windows programs produce."""

    def parse(self, data: bytes) -> str:
        text = self._decode(data)
        # Postgres cannot store NUL, and its presence means this is not text.
        if "\x00" in text:
            raise ParseError("This does not look like a text file.")
        text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            raise ParseError("The file contains no text.")
        return text

    def _decode(self, data: bytes) -> str:
        # Notepad and PowerShell can save UTF-16, which always starts with a marker.
        is_utf16 = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
        for encoding in ("utf-16",) if is_utf16 else ("utf-8-sig", "cp1252"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ParseError("The text encoding is not supported. Save the file as UTF-8.")


_PARSERS: dict[str, Parser] = {".txt": TextParser()}

SUPPORTED_EXTENSIONS = tuple(_PARSERS)


def is_supported(filename: str) -> bool:
    return PurePath(filename).suffix.lower() in _PARSERS


def parser_for(filename: str) -> Parser:
    try:
        return _PARSERS[PurePath(filename).suffix.lower()]
    except KeyError:
        raise ParseError("This file type is not supported.") from None
