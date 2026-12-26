"""The framework-free core: parsing and chunking."""

import math
import os
import subprocess
import sys
import uuid
from itertools import pairwise
from pathlib import Path

import pytest

from rag.chunking import OverlappingChunker, ParagraphChunker
from rag.embedding import MiniLmEmbedder
from rag.parsing import ParseError, TextParser, is_supported
from rag.retrieval import Passage, fuse

BACKEND = Path(__file__).resolve().parent.parent


def test_core_does_not_import_django() -> None:
    code = (
        "import sys, rag.chunking, rag.embedding, rag.parsing, rag.retrieval; "
        "sys.exit(any(m.split('.')[0] in ('django', 'apps') for m in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], cwd=BACKEND).returncode == 0  # noqa: S603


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


def test_paragraph_chunker_keeps_topics_apart_and_headings_with_their_text() -> None:
    text = "Handbook\n\nHoliday\n\nYou get 28 days.\n \nSick leave\nCall your manager."
    assert ParagraphChunker().split(text) == [
        "Handbook\n\nHoliday\n\nYou get 28 days.",
        "Sick leave\nCall your manager.",
    ]


@pytest.mark.parametrize("separator", [" ", "\n", "\n\n"])
def test_paragraph_chunks_fit_the_limit_and_lose_no_words(separator: str) -> None:
    words = [f"word{i}" for i in range(2000)]
    chunks = ParagraphChunker(max_chars=200, overlap=40).split(separator.join(words))

    assert all(len(chunk) <= 200 for chunk in chunks)
    assert list(dict.fromkeys(" ".join(chunks).split())) == words


def test_embeddings_are_unit_length_and_do_not_depend_on_the_batch() -> None:
    embedder = MiniLmEmbedder(BACKEND / "models")
    texts = ["holiday", "a much longer text about something else entirely " * 40]
    together = embedder.embed(texts)

    assert [len(vector) for vector in together] == [embedder.dimensions] * 2
    assert all(math.isclose(math.hypot(*vector), 1, rel_tol=1e-5) for vector in together)
    assert embedder.embed(texts[:1])[0] == pytest.approx(together[0], abs=1e-5)
    assert embedder.embed([]) == []


def test_model_runtime_telemetry_is_off_before_it_loads() -> None:
    code = (
        "import builtins, os, sys; load = builtins.__import__\n"
        "def check(name, *args, **kwargs):\n"
        "    if name == 'onnxruntime' and os.environ.get('ORT_DISABLE_TELEMETRY') != '1':\n"
        "        sys.exit('telemetry is on')\n"
        "    return load(name, *args, **kwargs)\n"
        "builtins.__import__ = check\n"
        "import rag.embedding; assert 'onnxruntime' in sys.modules"
    )
    env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    run = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env)  # noqa: S603
    assert run.returncode == 0


def test_missing_model_says_how_to_get_it(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"rag\.model_download"):
        MiniLmEmbedder(tmp_path).embed(["x"])


def test_fusion_prefers_passages_found_by_both_searches() -> None:
    a, b, c = (Passage(uuid.uuid4(), uuid.uuid4(), "a.txt", 0, "", 0.5) for _ in range(3))
    fused = fuse([[a, b], [c, b]], limit=10)

    assert [p.chunk_id for p in fused] == [b.chunk_id, a.chunk_id, c.chunk_id]
    assert fused[0].score == pytest.approx(2 / 62)
    assert len(fuse([[a, b], [c, b]], limit=1)) == 1
