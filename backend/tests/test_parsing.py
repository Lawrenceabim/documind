"""Reading each file type, and surviving hostile files."""

import io
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any
from unittest import mock

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from rag.chunking import ParagraphChunker, chunk_document
from rag.parsing import ParsedDocument, ParseError, content_matches, is_supported, parser_for
from rag.parsing import document as document_module
from rag.parsing import pdf as pdf_module
from rag.parsing.sandbox import parse_isolated

DATA = Path(__file__).parent / "data"


def headings(document: ParsedDocument) -> list[tuple[int, str]]:
    return [(h.level, h.title) for h in document.headings]


def passages(document: ParsedDocument) -> list[tuple[str, int | None, int | None, str]]:
    chunks = chunk_document(document, ParagraphChunker())
    return [(" > ".join(c.section_path), c.page_start, c.page_end, c.text) for c in chunks]


def make_pdf(*pages: str, bookmarks: tuple[tuple[str, int], ...] = (), password: str = "") -> bytes:
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }
    )
    for text in pages:
        page = writer.add_blank_page(600, 800)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F"): font})}
        )
        lines = "".join(f"({line}) Tj 0 -20 Td " for line in text.split("\n") if line)
        content = DecodedStreamObject()
        content.set_data(f"BT /F 12 Tf 50 700 Td {lines}ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
    for title, page_index in bookmarks:
        writer.add_outline_item(title=title, page_number=page_index)
    if password:
        writer.encrypt(password, algorithm="AES-256")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def make_docx(document: Any) -> bytes:
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def replace_in_docx(old: str, new: str, *, prefix: str = "") -> bytes:
    """A Word file with its main XML changed by hand, as an attacker could."""
    source = docx.Document()
    source.add_paragraph("PLACEHOLDER")
    output = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(make_docx(source))) as before,
        zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as after,
    ):
        for entry in before.infolist():
            content = before.read(entry)
            if entry.filename == "word/document.xml":
                declaration, body = content.decode().split("?>", 1)
                content = f"{declaration}?>{prefix}{body.replace(old, new)}".encode()
            after.writestr(entry.filename, content)
    return output.getvalue()


# --- File types ---------------------------------------------------------------


def test_supported_file_types() -> None:
    assert all(map(is_supported, ["Notes.TXT", "a.pdf", "a.docx", "a.md"]))
    assert not any(map(is_supported, ["a.doc", "a.docm", "a.html", "pdf", ""]))
    with pytest.raises(ParseError):
        parser_for("a.html")


def test_contents_must_fit_the_extension() -> None:
    pdf, word = make_pdf("Hello"), make_docx(docx.Document())
    assert content_matches("a.PDF", pdf[:1024]) and content_matches("a.docx", word[:1024])
    assert not content_matches("a.pdf", word[:1024])
    assert not content_matches("a.docx", b"\xd0\xcf\x11\xe0")  # .doc, or a password
    assert content_matches("a.md", b"anything")


# --- Text ---------------------------------------------------------------------


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_in_windows_encodings(encoding: str) -> None:
    text = "Café costs £5 — “quoted”"
    parsed = parser_for("a.txt").parse(f"{text}\r\nnext".encode(encoding))
    assert parsed == ParsedDocument(f"{text}\nnext")


@pytest.mark.parametrize("name", ["a.txt", "a.md"])
@pytest.mark.parametrize("data", [b"", b" \r\n ", b"PK\x03\x04\x00\x00", b"\xff\xfeabc", b"\x81"])
def test_empty_and_binary_files_are_refused(name: str, data: bytes) -> None:
    with pytest.raises(ParseError):
        parser_for(name).parse(data)


# --- Markdown -----------------------------------------------------------------


def test_markdown_headings_become_sections() -> None:
    text = """---
title: Not a heading
---
Intro.

# Guide to *our* `API`

## Is it free?

Yes.

```
# not a heading
```

> # quoted, not a heading

Setext
------
Last.
"""
    parsed = parser_for("a.md").parse(text.encode())
    assert headings(parsed) == [(1, "Guide to our API"), (2, "Is it free?"), (2, "Setext")]
    for heading in parsed.headings:
        assert heading.title.split()[-1] in parsed.text[heading.offset : heading.end]
    found = passages(parsed)
    # The question stays with its answer.
    answer = "# Guide to *our* `API`\n## Is it free?\nYes."
    assert ("Guide to our API > Is it free?", None, None, answer) in found
    assert found[-1] == ("Guide to our API > Setext", None, None, "Setext\n------\nLast.")


# --- PDF ----------------------------------------------------------------------


def test_pdf_passages_know_their_page_and_section() -> None:
    data = make_pdf(
        "Welcome.\n1.2 Refunds\nWithin 30 days, if the goods",
        "were damaged.\nShipping\nTwo days.",
        bookmarks=(("Refunds", 0), ("Shipping", 1), ("Not on the page", 1)),
    )
    assert passages(parser_for("a.pdf").parse(data)) == [
        ("", 1, 1, "Welcome."),
        ("Refunds", 1, 2, "1.2 Refunds\nWithin 30 days, if the goods\nwere damaged."),
        ("Shipping", 2, 2, "Shipping\nTwo days."),
    ]


def test_repeated_header_and_footer_are_kept_once_and_label_every_page() -> None:
    footer = "Harbeck Insurance, Cologne\nIssued 2 May 2026, page {} of 3"
    data = make_pdf(
        "Policy holder: Milan Okafor\nPremium: 39 euros\n" + footer.format(1),
        "Dental treatment: 500 euros\nDeductible: 50 euros\n" + footer.format(2),
        "Hotline: 0147\n" + footer.format(3),
    )
    document = parser_for("a.pdf").parse(data)
    assert passages(document) == [
        ("", 1, 1, footer.format(1)),
        ("", 1, 1, "Policy holder: Milan Okafor\nPremium: 39 euros"),
        ("", 2, 2, "Dental treatment: 500 euros\nDeductible: 50 euros"),
        ("", 3, 3, "Hotline: 0147"),
    ]
    chunks = chunk_document(document, ParagraphChunker())
    assert all("Harbeck Insurance" in chunk.context for chunk in chunks)


def test_text_runs_on_over_a_header_and_footer() -> None:
    data = make_pdf(
        "The Journal, 4 May\nMembers may leave the club at\nany time if they tell the board\n1",
        "The Journal, 4 May\nin writing.\n2",
    )
    assert "tell the board\nin writing." in passages(parser_for("a.pdf").parse(data))[-1][3]


@pytest.mark.parametrize(
    "pages",
    [
        ("Ann 10\nBob 20\nSum 30", "Ann 12\nBob 25\nSum 37"),  # tables with other numbers
        ("The same page.", "The same page."),
    ],
)
def test_lines_that_are_not_a_header_or_footer_stay(pages: tuple[str, ...]) -> None:
    document = parser_for("a.pdf").parse(make_pdf(*pages))
    assert document.text.split() == " ".join(pages).split()
    assert not any(document.page_labels)


def test_empty_pages_still_count() -> None:
    assert passages(parser_for("a.pdf").parse(make_pdf("", "Text.", "", "More."))) == [
        ("", 2, 2, "Text."),
        ("", 4, 4, "More."),
    ]


def test_words_broken_at_the_end_of_a_pdf_line_are_joined() -> None:
    # \255 is a soft hyphen in the PDF's own notation.
    pdf = make_pdf("unterneh\\255\nmerische Freiheit und IT-\nSicherheit")
    text = parser_for("a.pdf").parse(pdf).text
    assert text == "unternehmerische Freiheit und IT-\nSicherheit"


def test_pdf_with_broken_bookmarks_keeps_its_text() -> None:
    with mock.patch.object(PdfReader, "outline", new_callable=mock.PropertyMock) as outline:
        outline.side_effect = KeyError("/Title")
        assert parser_for("a.pdf").parse(make_pdf("Hello.")).text == "Hello."


def test_scanned_pdf_says_why_it_failed() -> None:
    with pytest.raises(ParseError, match="Scanned"):
        parser_for("a.pdf").parse(make_pdf("", ""))


def test_pdf_passwords() -> None:
    with pytest.raises(ParseError, match="password"):
        parser_for("a.pdf").parse(make_pdf("Secret", password="hunter2"))

    # Restricted against printing, but anyone can open it.
    writer = PdfWriter(clone_from=io.BytesIO(make_pdf("Open")))
    writer.encrypt("", "owner", algorithm="AES-256")
    output = io.BytesIO()
    writer.write(output)
    assert parser_for("a.pdf").parse(output.getvalue()).text == "Open"


# --- Word ---------------------------------------------------------------------


def test_word_headings_lists_and_tables() -> None:
    source = docx.Document()
    source.add_heading("Guide", 0)
    source.add_heading("Opening", 1)
    source.add_paragraph("First:")
    source.add_paragraph("Unlock", style="List Bullet")
    source.add_paragraph("Lights on", style="List Bullet")
    source.add_heading("Prices", 2)
    table = source.add_table(2, 2)
    for cell, text in zip(table._cells, ["Drink", "Price", "Tea", "2 euros"], strict=True):
        cell.text = text
    table.cell(1, 1).add_table(1, 1).cell(0, 0).text = "nested"
    own_style = source.styles.add_style("Chapter", 1)
    own_style.base_style = source.styles["Heading 1"]
    source.add_paragraph("Closing", style="Chapter")

    parsed = parser_for("a.docx").parse(make_docx(source))
    assert headings(parsed) == [(0, "Guide"), (1, "Opening"), (2, "Prices"), (1, "Closing")]
    assert parsed.page_starts == ()
    assert "Unlock\nLights on" in parsed.text
    assert "Prices\nDrink | Price\nTea | 2 euros nested\n" in parsed.text
    assert parsed.text.count("nested") == 1


def test_word_text_that_is_easy_to_miss() -> None:
    source = docx.Document()
    paragraph = source.add_paragraph("Pay ")
    for xml in (
        "<w:del {}><w:r><w:delText>10</w:delText></w:r></w:del>",
        "<w:ins {}><w:r><w:t>20</w:t></w:r></w:ins>",
        "<w:sdt {}><w:sdtContent><w:r><w:t> euros</w:t></w:r></w:sdtContent></w:sdt>",
    ):
        paragraph._p.append(parse_xml(xml.format(nsdecls("w"))))
    control = (
        "<w:sdt {}><w:sdtContent><w:p><w:r><w:t>Cover page</w:t></w:r></w:p></w:sdtContent></w:sdt>"
    )
    source.element.body.insert(0, parse_xml(control.format(nsdecls("w"))))
    assert parser_for("a.docx").parse(make_docx(source)).text == "Cover page\n\nPay 20 euros"


# --- Hostile files --------------------------------------------------------------


def test_isolated_parser_gives_the_same_result() -> None:
    for name in ("travel-policy.pdf", "barista-guide.docx", "customer-faq.md"):
        data = (DATA / name).read_bytes()
        assert parse_isolated(name, data) == parser_for(name).parse(data), name


@pytest.mark.parametrize("name", ["travel-policy.pdf", "barista-guide.docx"])
def test_damaged_files_fail_with_a_reason(name: str) -> None:
    data = (DATA / name).read_bytes()
    with pytest.raises(ParseError, match=r"damaged|No text"):
        parse_isolated(name, data[: len(data) // 3])
    with pytest.raises(ParseError, match="damaged"):
        parse_isolated(name, data[:8] + b"garbage")


def test_zip_bomb_is_refused_without_unpacking_it() -> None:
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        with archive.open("word/document.xml", "w", force_zip64=True) as entry:
            for _ in range(201):
                entry.write(bytes(1024 * 1024))
    assert len(bomb.getvalue()) < 1024 * 1024
    with pytest.raises(ParseError, match="unpacked"):
        parse_isolated("a.docx", bomb.getvalue())


def test_xml_entities_cannot_read_server_files(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("database password")
    entity = f'<!DOCTYPE x [<!ENTITY leak SYSTEM "{secret.as_uri()}">]>'
    data = replace_in_docx("PLACEHOLDER", "before &leak; after", prefix=entity)
    try:
        text = parse_isolated("a.docx", data).text
    except ParseError:
        return
    assert "password" not in text


def test_xml_entities_cannot_multiply() -> None:
    levels = "".join(
        f'<!ENTITY e{i} "{f"&e{i - 1};" * 10 if i else "ha" * 10}">' for i in range(10)
    )
    data = replace_in_docx("PLACEHOLDER", "x &e9;", prefix=f"<!DOCTYPE x [{levels}]>")
    try:
        assert len(parse_isolated("a.docx", data).text) < 100
    except ParseError:
        pass


def test_page_and_text_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf_module, "MAX_PAGES", 2)
    with pytest.raises(ParseError, match="more than 2 pages"):
        parser_for("a.pdf").parse(make_pdf("a", "b", "c"))
    monkeypatch.setattr(document_module, "MAX_CHARACTERS", 10)
    with pytest.raises(ParseError, match="more than 10 characters"):
        parser_for("a.txt").parse(b"x" * 11)


def test_a_parser_that_uses_too_much_memory_or_time_is_stopped() -> None:
    text = b"# Title\n\nwords\n\n" * 400_000
    with pytest.raises(ParseError, match="too large or complex"):
        parse_isolated("a.md", text, memory=150 * 1024 * 1024)
    with pytest.raises(ParseError, match="too large or complex"):
        parse_isolated("a.md", text, timeout=1)


def test_parser_process_gets_no_secrets_and_no_file_name() -> None:
    with mock.patch.object(subprocess, "run", wraps=subprocess.run) as run:
        parse_isolated("--private name.txt", b"Hello")
    assert set(run.call_args.kwargs["env"]) == {"PYTHONDONTWRITEBYTECODE"}
    assert not any("private" in argument for argument in run.call_args.args[0])


def test_parser_process_cannot_write_files(tmp_path: Path) -> None:
    code = (
        "import io, sys; from rag.parsing.__main__ import main\n"
        "sys.stdin = io.TextIOWrapper(io.BytesIO(b'hi')); main('.txt', 10, 2**30)\n"
        "import signal; signal.signal(signal.SIGXFSZ, signal.SIG_IGN)\n"
        f"f = open({str(tmp_path / 'x')!r}, 'wb', buffering=0)\n"
        "try: f.write(b'x')\n"
        "except OSError: sys.exit(42)"
    )
    run = subprocess.run([sys.executable, "-c", code], cwd=DATA.parent.parent)  # noqa: S603
    assert run.returncode == 42


def test_crash_of_the_parser_process_is_not_blamed_on_the_file() -> None:
    crashed = subprocess.CompletedProcess([], returncode=-9, stdout=b"")
    with mock.patch.object(subprocess, "run", return_value=crashed):
        with pytest.raises(RuntimeError):
            parse_isolated("a.txt", b"Hello")


def test_text_that_postgres_cannot_store_is_cleaned() -> None:
    builder = document_module.DocumentBuilder()
    builder.add("a\x00b\ud800c")
    assert builder.build().text == "ab?c"
