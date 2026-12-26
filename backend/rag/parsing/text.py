"""Plain text files."""

import codecs

from .document import DocumentBuilder, ParsedDocument, ParseError


def decode(data: bytes) -> str:
    """Read text, including the encodings Windows programs produce."""
    # Notepad and PowerShell can save UTF-16, which always starts with a marker.
    is_utf16 = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    for encoding in ("utf-16",) if is_utf16 else ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            raise ParseError("This does not look like a text file.")
        return text.replace("\r\n", "\n").replace("\r", "\n").strip()
    raise ParseError("The text encoding is not supported. Save the file as UTF-8.")


class TextParser:
    def parse(self, data: bytes) -> ParsedDocument:
        builder = DocumentBuilder()
        builder.add(decode(data))
        return builder.build()
