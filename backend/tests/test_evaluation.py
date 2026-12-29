"""Metrics, golden sets and the evaluation run."""

import json
import math
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from django.core.management import call_command

from apps.knowledge.evaluation import evaluate
from apps.knowledge.models import Chunk, Document, KnowledgeBase
from apps.tenancy.models import Organisation
from rag.chunking import Chunk as ParsedChunk
from rag.evaluation import (
    GoldenSetError,
    Quote,
    chunks_with,
    difference_interval,
    find_quote,
    load_golden_set,
    report,
    score,
)
from rag.parsing import ParsedDocument, parser_for

from .conftest import Tenant

BACKEND = Path(__file__).resolve().parent.parent
EVALUATION = BACKEND / "evaluation"
HANDBOOK = BACKEND / "tests/data/company-handbook.txt"


def validate(content: Any, schema: str) -> None:
    schema_file = EVALUATION / "schemas" / f"{schema}.schema.json"
    jsonschema.validate(content, json.loads(schema_file.read_text()))


# --- Metrics, worked out by hand ----------------------------------------------


def test_metrics_for_one_fact_found_at_rank_three() -> None:
    ranking = [set(), set(), {0}, set(), set()]
    assert score(ranking, relevant=[{0}], fact_count=1) == {
        "precision@5": 1 / 5,
        "recall@5": 1,
        "recall@10": 1,
        "mrr@10": 1 / 3,
        "ndcg@10": 1 / math.log2(4),  # 0.5, because the ideal is 1 / log2(2) = 1
    }


def test_metrics_for_two_facts_with_one_below_the_top_five() -> None:
    ranking = [set(), {0}, set(), set(), set(), set(), {1}, set(), set(), set()]
    result = score(ranking, relevant=[{0}, {1}], fact_count=2)

    assert result["precision@5"] == 1 / 5
    assert result["recall@5"] == 1 / 2
    assert result["recall@10"] == 1
    assert result["mrr@10"] == 1 / 2
    found = 1 / math.log2(3) + 1 / math.log2(8)
    ideal = 1 / math.log2(2) + 1 / math.log2(3)
    assert result["ndcg@10"] == pytest.approx(found / ideal)


def test_repeating_a_fact_is_precise_but_earns_no_more_ndcg() -> None:
    relevant = [{0}, {0}, {1}]
    repeated = score([{0}, {0}, {1}], relevant, fact_count=2)
    varied = score([{0}, {1}, {0}], relevant, fact_count=2)

    assert repeated["precision@5"] == varied["precision@5"] == 3 / 5
    assert varied["ndcg@10"] == 1
    assert repeated["ndcg@10"] < 1


def test_one_passage_with_both_facts_is_the_best_possible_answer() -> None:
    relevant = [{0}, {0, 1}]
    assert score([{0, 1}], relevant, fact_count=2)["ndcg@10"] == 1
    assert score([{0}, {0, 1}], relevant, fact_count=2)["ndcg@10"] < 1


def test_a_fact_that_no_chunk_holds_lowers_the_score() -> None:
    result = score([{0}], relevant=[{0}], fact_count=2)
    assert result["recall@10"] == 1 / 2
    assert result["ndcg@10"] < 1


def test_finding_nothing_scores_zero() -> None:
    assert set(score([], relevant=[{0}], fact_count=1).values()) == {0}
    assert set(score([set()] * 10, relevant=[], fact_count=1).values()) == {0}


def test_results_below_rank_ten_do_not_count() -> None:
    assert set(score([set()] * 10 + [{0}], [{0}], fact_count=1).values()) == {0}


def test_interval_shows_whether_a_difference_could_be_chance() -> None:
    always_better = difference_interval([0.6] * 20, [0.5] * 20)
    assert always_better == pytest.approx((0.1, 0.1))
    low, high = difference_interval([1, 0] * 10, [0, 1] * 10)
    assert low < 0 < high


# --- Quotes -------------------------------------------------------------------


def test_quote_is_found_across_line_breaks() -> None:
    document = ParsedDocument("One.\nRefunds take\n30 days.", page_starts=(0, 5))
    start, end = find_quote(document, Quote("a.pdf", 2, "Refunds take 30 days."))
    assert document.text[start:end] == "Refunds take\n30 days."


@pytest.mark.parametrize(
    ("text", "page", "problem"),
    [("three", 1, "found 0 times"), ("one", 1, "found 2 times"), ("two", 9, "is on page 1")],
)
def test_quote_must_be_unique_and_on_its_page(text: str, page: int, problem: str) -> None:
    document = ParsedDocument("one two one", page_starts=(0,))
    with pytest.raises(GoldenSetError, match=problem):
        find_quote(document, Quote("a.pdf", page, text))


def test_chunk_counts_if_it_holds_half_of_the_quote() -> None:
    def chunk(start: int, end: int) -> ParsedChunk:
        return ParsedChunk("x" * (end - start), start, (), None, None)

    quote = (10, 20)
    assert chunks_with(quote, [chunk(0, 14), chunk(14, 30)]) == {1}
    assert chunks_with(quote, [chunk(0, 15), chunk(15, 30)]) == {0, 1}
    assert chunks_with(quote, [chunk(0, 13), chunk(13, 17), chunk(17, 30)]) == set()


# --- The run ------------------------------------------------------------------


@pytest.fixture
def small_set(tmp_path: Path) -> tuple[Path, Path]:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / HANDBOOK.name).write_bytes(HANDBOOK.read_bytes())
    quote = {
        "document": HANDBOOK.name,
        "page": None,
        "quote": "Every full-time employee gets 28 days of paid holiday each year.",
    }
    question = {
        "id": "q1",
        "question": "How many days of paid holiday does an employee get?",
        "kind": "direct",
        "answer": "28.",
        "facts": [{"quotes": [quote]}],
    }
    golden_set = {
        "format": "documind.golden-set",
        "format_version": 1,
        "name": "small",
        "version": 1,
        "questions": [question],
    }
    path = tmp_path / "golden-set.json"
    path.write_text(json.dumps(golden_set))
    return path, corpus


def test_run_uses_real_search_and_leaves_no_trace(
    acme: Tenant, upload: Any, small_set: tuple[Path, Path], app_role: None
) -> None:
    upload(acme, "Every full-time employee gets 99 days of paid holiday each year.")
    path, corpus = small_set

    def everything() -> list[Any]:
        tables = (Organisation, KnowledgeBase, Document, Chunk)
        return [list(table.objects.order_by("id").values()) for table in tables]

    before = everything()
    run = evaluate(load_golden_set(path), corpus)

    assert everything() == before
    validate(run, "retrieval-run")
    assert [c["name"] for c in run["configs"]] == [
        f"{chunker}/{mode}"
        for chunker in ("paragraph", "window")
        for mode in ("hybrid", "semantic", "keyword")
    ]
    for config in run["configs"]:
        assert config["metrics"]["ndcg@10"] == 1, config["name"]
        # Another organisation has a similar passage. It must not be in the results.
        passages = config["results"][0]["passages"]
        assert {p["document"] for p in passages} == {HANDBOOK.name}
    assert "| paragraph/hybrid | " in report(run)


@pytest.mark.django_db
def test_runs_agree_even_when_passages_tie(small_set: tuple[Path, Path]) -> None:
    path, corpus = small_set
    for number in range(4):
        (corpus / f"copy-{number}.txt").write_bytes(HANDBOOK.read_bytes())

    def passages() -> list[Any]:
        run = evaluate(load_golden_set(path), corpus)
        return [config["results"][0]["passages"] for config in run["configs"]]

    assert passages() == passages()


@pytest.mark.django_db
def test_command_saves_the_run(small_set: tuple[Path, Path], tmp_path: Path, capsys: Any) -> None:
    path, corpus = small_set
    output = tmp_path / "run.json"
    call_command("evaluate_retrieval", golden_set=path, corpus=[corpus], output=output)
    validate(json.loads(output.read_text()), "retrieval-run")
    assert "1 questions, 1 documents" in capsys.readouterr().out


def test_golden_set_with_a_missing_document_is_refused(small_set: tuple[Path, Path]) -> None:
    path, corpus = small_set
    (corpus / HANDBOOK.name).unlink()
    with pytest.raises(GoldenSetError, match=HANDBOOK.name):
        evaluate(load_golden_set(path), corpus)


@pytest.mark.django_db
def test_folders_are_searched_together(small_set: tuple[Path, Path], tmp_path: Path) -> None:
    path, corpus = small_set
    more = tmp_path / "more"
    more.mkdir()
    (more / "other.txt").write_text("Employees who travel by train get their ticket paid back.")

    run = evaluate(load_golden_set(path), corpus, more)

    assert [document["document"] for document in run["corpus"]] == [HANDBOOK.name, "other.txt"]


def test_two_folders_with_the_same_file_name_are_refused(
    small_set: tuple[Path, Path], tmp_path: Path
) -> None:
    path, corpus = small_set
    more = tmp_path / "more"
    more.mkdir()
    (more / HANDBOOK.name).write_text("Another text.")
    with pytest.raises(GoldenSetError, match=HANDBOOK.name):
        evaluate(load_golden_set(path), corpus, more)


@pytest.mark.parametrize("content", ["[]", "{}", '{"format": "other", "format_version": 1}', "no"])
def test_malformed_golden_set_is_refused(tmp_path: Path, content: str) -> None:
    path = tmp_path / "golden-set.json"
    path.write_text(content)
    with pytest.raises(GoldenSetError):
        load_golden_set(path)


# --- The files in the repository ----------------------------------------------


@pytest.mark.parametrize(
    ("golden_set_name", "corpus"),
    [
        ("golden-set.json", "corpus"),
        ("golden-set-de.json", "corpus-de"),
        ("golden-set-de-en.json", "corpus"),
        ("golden-set-demo.json", "corpus-demo"),
    ],
)
def test_bundled_golden_sets_fit_the_documents(golden_set_name: str, corpus: str) -> None:
    """Fails if an edit breaks a quote, or a parser update changes the text."""
    path = EVALUATION / golden_set_name
    validate(json.loads(path.read_text(encoding="utf-8")), "golden-set")
    golden_set = load_golden_set(path)
    for name in golden_set.documents:
        document = parser_for(name).parse((EVALUATION / corpus / name).read_bytes())
        for question in golden_set.questions:
            for fact in question.facts:
                for quote in fact:
                    if quote.document == name:
                        find_quote(document, quote)


@pytest.mark.parametrize("suffix", ["", "-de", "-de-en", "-demo"])
def test_published_baselines_are_valid_runs_of_the_bundled_golden_sets(suffix: str) -> None:
    run = json.loads((EVALUATION / f"baseline{suffix}.json").read_text(encoding="utf-8"))
    validate(run, "retrieval-run")
    assert (
        run["golden_set"]["sha256"]
        == load_golden_set(EVALUATION / f"golden-set{suffix}.json").sha256
    )
