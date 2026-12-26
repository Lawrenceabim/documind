"""Markdown files. The text is kept as written, because tables and code read best that way."""

import re
from itertools import pairwise

from markdown_it import MarkdownIt
from markdown_it.token import Token

from .document import DocumentBuilder, ParsedDocument
from .text import decode

# Metadata that many tools put at the top. Markdown itself would read its last line
# as a heading.
_FRONT_MATTER = re.compile(r"---\n.*?\n---(?:\n|\Z)", re.DOTALL)


class MarkdownParser:
    def parse(self, data: bytes) -> ParsedDocument:
        text = decode(data)
        builder = DocumentBuilder()
        if front_matter := _FRONT_MATTER.match(text):
            builder.add(front_matter[0])
            text = text[front_matter.end() :]

        # A real Markdown parser, because a "#" line inside a code block is not a heading.
        tokens = MarkdownIt("commonmark").parse(text)
        lines = text.split("\n")
        done = 0
        for opening, content in pairwise(tokens):
            # Level 0 leaves out headings inside quotes and lists.
            if opening.type == "heading_open" and opening.level == 0 and opening.map:
                start, end = opening.map
                builder.add("\n".join(lines[done:start]))
                builder.add_heading(
                    int(opening.tag[1:]), _plain_text(content), "\n".join(lines[start:end])
                )
                done = end
        builder.add("\n".join(lines[done:]))
        return builder.build()


def _plain_text(token: Token) -> str:
    """The words of a heading, without the markup."""
    return "".join(
        " " if child.type in ("softbreak", "hardbreak") else child.content
        for child in token.children or []
        if child.type != "html_inline"
    )
