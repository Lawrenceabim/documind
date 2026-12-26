"""The framework-free core: parsing and chunking."""

import subprocess
import sys
from itertools import pairwise
from pathlib import Path

import pytest

from rag.chunking import OverlappingChunker
from rag.parsing import ParseError, TextParser, is_supported


def test_core_does_not_import_django() -> None:
    code = (
        "import sys, rag.chunking, rag.parsing, rag.retrieval; "
        "sys.exit(any(m.split('.')[0] in ('django', 'apps') for m in sys.modules))"
    )
    backend = Path(__file__).resolve().parent.parent
    assert subprocess.run([sys.executable, "-c", code], cwd=backend).returncode == 0  # noqa: S603


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_parser_reads_windows_encodings(encoding: str) -> None:
    text = "Café costs £5 — “quoted”"
    assert TextParser().parse(f"{text}\r\nnext".encode(encoding)) == f"{text}\nnext"


@pytest.mark.parametrize("data", [b"", b" \r\n ", b"PK\x03\x04\x00\x00", b"\xff\xfeabc", b"\x81"])
def test_text_parser_rejects_empty_and_binary_files(data: bytes) -> None:
    with pytest.raises(ParseError):
        TextParser().parse(data)


def test_supported_file_types() -> None:
    assert is_supported("Notes.TXT")
    assert not is_supported("notes.pdf")
    assert not is_supported("txt")


def test_short_text_is_one_chunk() -> None:
    assert OverlappingChunker().split("Hello there.") == ["Hello there."]


def test_chunks_fit_the_limit_and_lose_no_words() -> None:
    words = [f"word{i}" for i in range(2000)]
    chunks = OverlappingChunker(max_chars=200, overlap=40).split(" ".join(words))

    assert all(len(chunk) <= 200 for chunk in chunks)
    assert list(dict.fromkeys(" ".join(chunks).split())) == words  # overlap repeats, never cuts
    assert all(set(a.split()) & set(b.split()) for a, b in pairwise(chunks))


def test_chunks_prefer_paragraph_breaks() -> None:
    first, second = "a " * 40 + "end.", "b " * 40 + "end."
    chunks = OverlappingChunker(max_chars=120, overlap=0).split(f"{first}\n\n{second}")
    assert chunks == [first, second]


def test_text_without_spaces_still_splits() -> None:
    chunks = OverlappingChunker(max_chars=100, overlap=20).split("x" * 1000)
    assert max(map(len, chunks)) == 100
    assert sum(map(len, chunks)) >= 1000


def test_overlap_that_could_loop_forever_is_refused() -> None:
    with pytest.raises(ValueError, match="overlap"):
        OverlappingChunker(max_chars=100, overlap=50)
