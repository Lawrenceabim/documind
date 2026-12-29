"""The framework-free core: chunking, embedding and fusion."""

import math
import os
import subprocess
import sys
import uuid
from itertools import pairwise
from pathlib import Path

import pytest

from rag.chunking import Chunker, OverlappingChunker, ParagraphChunker, TokenWindowChunker
from rag.embedding import GemmaEmbedder
from rag.names import names_document, possible_name
from rag.retrieval import Passage, fuse

BACKEND = Path(__file__).resolve().parent.parent


def split(chunker: Chunker, text: str) -> list[str]:
    return [text[start:end] for start, end in chunker.split(text)]


def test_core_does_not_import_django() -> None:
    code = (
        "import sys, rag.chunking, rag.embedding, rag.evaluation, rag.parsing.sandbox, "
        "rag.retrieval; "
        "sys.exit(any(m.split('.')[0] in ('django', 'apps') for m in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], cwd=BACKEND).returncode == 0  # noqa: S603


def test_short_text_is_one_chunk() -> None:
    assert split(OverlappingChunker(), "Hello there.") == ["Hello there."]


def test_chunks_fit_the_limit_and_lose_no_words() -> None:
    words = [f"word{i}" for i in range(2000)]
    chunks = split(OverlappingChunker(max_chars=200, overlap=40), " ".join(words))

    assert all(len(chunk) <= 200 for chunk in chunks)
    assert list(dict.fromkeys(" ".join(chunks).split())) == words  # overlap repeats, never cuts
    assert all(set(a.split()) & set(b.split()) for a, b in pairwise(chunks))


def test_chunks_prefer_paragraph_breaks() -> None:
    first, second = "a " * 40 + "end.", "b " * 40 + "end."
    chunks = split(OverlappingChunker(max_chars=120, overlap=0), f"{first}\n\n{second}")
    assert chunks == [first, second]


def test_text_without_spaces_still_splits() -> None:
    chunks = split(OverlappingChunker(max_chars=100, overlap=20), "x" * 1000)
    assert max(map(len, chunks)) == 100
    assert sum(map(len, chunks)) >= 1000


def test_overlap_that_could_loop_forever_is_refused() -> None:
    with pytest.raises(ValueError, match="overlap"):
        OverlappingChunker(max_chars=100, overlap=50)


def test_paragraph_chunker_keeps_topics_apart_and_headings_with_their_text() -> None:
    text = "Handbook\n\nHoliday\n\nYou get 28 days.\n \nSick leave\nCall your manager."
    assert split(ParagraphChunker(), text) == [
        "Handbook\n\nHoliday\n\nYou get 28 days.",
        "Sick leave\nCall your manager.",
    ]


def test_long_paragraph_is_cut_between_sentences_not_at_line_ends() -> None:
    # As in a PDF, where every line ends in a line break and there are no blank lines.
    sentence = "The controller shall keep a record of\nall processing and show it on request."
    chunks = split(ParagraphChunker(), "\n".join([sentence] * 20))
    assert len(chunks) > 1
    assert all(chunk.startswith("The controller") for chunk in chunks)
    assert all(chunk.endswith("on request.") for chunk in chunks)


def test_list_is_cut_between_items() -> None:
    items = "\n".join(f"({letter})  the right to do\nsomething useful;" for letter in "abcdefgh")
    chunks = split(OverlappingChunker(max_chars=120, overlap=20), items)
    assert all(chunk.startswith("(") and chunk.endswith(";") for chunk in chunks)


def test_label_stays_with_its_value() -> None:
    lines = [f"Number of item {i}: {i} pieces" for i in range(40)]
    chunks = split(OverlappingChunker(max_chars=200, overlap=40), "\n".join(lines))
    assert len(chunks) > 1
    assert {line for chunk in chunks for line in chunk.split("\n")} == set(lines)


def test_dot_of_an_abbreviation_does_not_end_a_sentence() -> None:
    text = "This takes approx. five days and " + "goes on and " * 5 + "on. Then it stops there."
    chunks = split(OverlappingChunker(max_chars=110, overlap=10), text)
    assert chunks[-1] == "Then it stops there."


def test_only_a_sentence_that_had_to_be_cut_is_repeated() -> None:
    chunker = OverlappingChunker(max_chars=100, overlap=30)
    text = " ".join(["First sentence, which is long enough to fill it."] * 4)
    assert " ".join(split(chunker, text)) == text
    cut = split(chunker, "word " * 60)
    assert sum(map(len, cut)) > 300


@pytest.mark.parametrize("separator", [" ", "\n", "\n\n"])
def test_paragraph_chunks_fit_the_limit_and_lose_no_words(separator: str) -> None:
    words = [f"word{i}" for i in range(2000)]
    chunks = split(ParagraphChunker(max_chars=200, overlap=40), separator.join(words))

    assert all(len(chunk) <= 200 for chunk in chunks)
    assert list(dict.fromkeys(" ".join(chunks).split())) == words


def test_token_windows_fill_the_model_input_and_lose_no_words() -> None:
    embedder = GemmaEmbedder(BACKEND / "models")
    words = [f"pseudonymisation{i}," for i in range(500)]
    chunks = split(TokenWindowChunker(embedder.count_tokens), " ".join(words))
    sizes = embedder.count_tokens(chunks)

    assert max(sizes) <= 254
    assert min(sizes[:-1]) > 200  # words count a little more alone than in a sentence
    assert list(dict.fromkeys(" ".join(chunks).split())) == words
    assert all(set(a.split()) & set(b.split()) for a, b in pairwise(chunks))


def test_token_windows_split_text_without_spaces() -> None:
    chunker = TokenWindowChunker(lambda words: [len(word) for word in words])
    chunks = split(chunker, "." * 1000)
    assert max(map(len, chunks)) <= 254
    assert sum(map(len, chunks)) >= 1000


def test_token_windows_always_end() -> None:
    chunker = TokenWindowChunker(lambda words: [1000] * len(words))
    assert split(chunker, "a b c") == ["a", "b", "c"]
    assert split(chunker, "  ") == []
    with pytest.raises(ValueError, match="overlap"):
        TokenWindowChunker(len, max_tokens=100, overlap=50)  # type: ignore[arg-type]


def test_embeddings_are_unit_length_and_do_not_depend_on_the_batch() -> None:
    embedder = GemmaEmbedder(BACKEND / "models")
    texts = ["holiday", "a much longer text about something else entirely " * 40]
    together = embedder.embed_passages(texts, ["", ""])

    assert [len(vector) for vector in together] == [embedder.dimensions] * 2
    assert all(math.isclose(math.hypot(*vector), 1, rel_tol=1e-5) for vector in together)
    # Not exactly equal, because the compressed model rounds differently in each batch.
    alone = embedder.embed_passages(texts[:1], [""])[0]
    assert math.sumprod(alone, together[0]) == pytest.approx(1, abs=0.001)
    assert embedder.embed_passages([], []) == []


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
        GemmaEmbedder(tmp_path).embed_question("x")


def test_fusion_prefers_passages_found_by_both_searches() -> None:
    a, b, c = (
        Passage(uuid.uuid4(), uuid.uuid4(), "a.txt", 0, "", [], None, None, 0.5) for _ in range(3)
    )
    fused = fuse([(1, [a, b]), (1, [c, b])], limit=10)

    assert [p.chunk_id for p in fused] == [b.chunk_id, a.chunk_id, c.chunk_id]
    assert fused[0].score == pytest.approx(2 / 62)
    assert len(fuse([(1, [a, b]), (1, [c, b])], limit=1)) == 1


@pytest.mark.parametrize(
    ("question", "file_name", "expected"),
    [
        ("DORA Article 30", "dora.pdf", True),
        ("Wie definiert NIS2 einen Vorfall?", "NIS2.pdf", True),
        ("When does the Digital Operational Resilience Act apply?", "dora.pdf", True),
        ("CRA Annex III", "Cyber Resilience Act.pdf", True),
        ("Which risk is first in the OWASP Top 10?", "owasp-top-10-2025.md", True),
        ("what does the company handbook say about holiday", "company_handbook.txt", True),
        ("What does the company say?", "company_handbook.txt", False),
        ("How do I report a security problem?", "security.pdf", False),
        ("Security", "security.pdf", False),
        ("can risk assessments wait?", "cra.pdf", False),
        ("What does A say in 2025?", "a.txt", False),
        ("What happened in 2025?", "2025.pdf", False),
    ],
)
def test_a_question_can_name_a_document(question: str, file_name: str, expected: bool) -> None:
    assert names_document(question, file_name) is expected


def test_a_name_in_small_letters_is_only_a_possible_name() -> None:
    assert possible_name("dora article 30", "DORA.pdf") == "DORA"
    assert possible_name("dora article 30", "dora-guide.pdf") is None
    assert possible_name("adorable", "dora.pdf") is None
