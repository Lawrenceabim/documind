"""Measures how well search finds the passages that answer a set of test questions.

A golden set is a list of questions with the facts that answer each one. A fact is given
as exact quotes from the documents, not as chunk ids, so the same golden set can judge any
way of splitting them. docs/evaluation.md explains the metrics and both file formats.
"""

import hashlib
import json
import random
import re
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from math import log2
from pathlib import Path
from statistics import fmean
from typing import Any

from .chunking import Chunk
from .parsing import ParsedDocument

GOLDEN_SET_FORMAT = "documind.golden-set"
RUN_FORMAT = "documind.retrieval-run"
FORMAT_VERSION = 1

# How many results are scored per question. Precision and recall also look at the top 5.
DEPTH = 10
METRICS = ("precision@5", "recall@5", "recall@10", "mrr@10", "ndcg@10")


class GoldenSetError(Exception):
    """The golden set is malformed, or does not fit the documents."""


# --- Golden sets --------------------------------------------------------------


@dataclass(frozen=True)
class Quote:
    document: str  # file name
    page: int | None  # counted from 1; None when the format has no pages
    text: str  # copied from the document; differences in white space do not matter


# One thing the reader needs to know, and every place that says it. Any one is enough.
type Fact = tuple[Quote, ...]


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    kind: str  # results are also reported per kind
    answer: str
    facts: tuple[Fact, ...]


@dataclass(frozen=True)
class GoldenSet:
    name: str
    version: int
    sha256: str  # of the file, so that a run says exactly which questions it used
    questions: tuple[Question, ...]

    @property
    def documents(self) -> list[str]:
        return sorted(
            {quote.document for q in self.questions for fact in q.facts for quote in fact}
        )


def load_golden_set(path: Path) -> GoldenSet:
    data = path.read_bytes()
    try:
        content = json.loads(data)
        if (content["format"], content["format_version"]) != (GOLDEN_SET_FORMAT, FORMAT_VERSION):
            raise GoldenSetError(f"{path} is not a golden set of format version {FORMAT_VERSION}.")
        questions = tuple(
            Question(
                id=q["id"],
                question=q["question"],
                kind=q["kind"],
                answer=q["answer"],
                facts=tuple(
                    tuple(Quote(x["document"], x["page"], x["quote"]) for x in fact["quotes"])
                    for fact in q["facts"]
                ),
            )
            for q in content["questions"]
        )
        name, version = content["name"], content["version"]
    except (ValueError, KeyError, TypeError) as error:
        raise GoldenSetError(f"{path} is not a valid golden set: {error!r}") from error
    if not questions or not all(q.facts and all(q.facts) for q in questions):
        raise GoldenSetError("Every question needs a fact, and every fact needs a quote.")
    if len({q.id for q in questions}) != len(questions):
        raise GoldenSetError("Two questions have the same id.")
    return GoldenSet(name, version, hashlib.sha256(data).hexdigest(), questions)


# --- Judging passages ---------------------------------------------------------


def find_quote(document: ParsedDocument, quote: Quote) -> tuple[int, int]:
    """Where a quote starts and ends in the document's text. It must be there exactly once."""
    pattern = r"\s+".join(re.escape(word) for word in quote.text.split())
    matches = [match.span() for match in re.finditer(pattern, document.text)] if pattern else []
    if len(matches) != 1:
        raise GoldenSetError(
            f'{quote.document}: this quote was found {len(matches)} times: "{quote.text}"'
        )
    [(start, end)] = matches
    page = document.page_at(start)
    if page != quote.page:
        raise GoldenSetError(
            f'{quote.document}: this quote is on page {page}, not {quote.page}: "{quote.text}"'
        )
    return start, end


def chunks_with(span: tuple[int, int], chunks: Sequence[Chunk]) -> set[int]:
    """Positions of the chunks that contain at least half of a quote.

    Half, because a chunker may cut a quote in two. If it scatters the quote over more
    chunks, none of them is useful to a reader and none counts.
    """
    start, end = span
    return {
        position
        for position, chunk in enumerate(chunks)
        if 2 * (min(end, chunk.start + len(chunk.text)) - max(start, chunk.start)) >= end - start
    }


# --- Metrics ------------------------------------------------------------------


def score(
    ranking: Sequence[AbstractSet[int]],
    relevant: Sequence[AbstractSet[int]],
    fact_count: int,
) -> dict[str, float]:
    """Compute every metric for one question. Its facts are numbered from 0.

    `ranking` has one entry per result, best first: the facts that the passage states,
    empty if it is not relevant. `relevant` has the same for every relevant passage in
    the index, in any order, which shows how good a ranking could have been.
    """
    ranking = ranking[:DEPTH]
    # A fact that no chunk holds still counts, or bad chunking would go unnoticed.
    lost = set(range(fact_count)).difference(*relevant)
    ideal = _best_order([*relevant, *({number} for number in lost)])[:DEPTH]
    first_hit = next((rank for rank, found in enumerate(ranking, 1) if found), None)
    return {
        "precision@5": sum(1 for found in ranking[:5] if found) / 5,
        "recall@5": len(set().union(*ranking[:5])) / fact_count,
        "recall@10": len(set().union(*ranking)) / fact_count,
        "mrr@10": 1 / first_hit if first_hit else 0.0,
        "ndcg@10": _dcg(ranking) / _dcg(ideal),
    }


def _dcg(ranking: Sequence[AbstractSet[int]]) -> float:
    """Each fact earns points once, fewer the lower it first appears."""
    seen: set[int] = set()
    total = 0.0
    for rank, found in enumerate(ranking, start=1):
        total += len(found - seen) / log2(rank + 1)
        seen |= found
    return total


def _best_order(passages: Sequence[AbstractSet[int]]) -> list[AbstractSet[int]]:
    """The passage with the most new facts first, then again for what is left."""
    left, seen, order = list(passages), set[int](), list[AbstractSet[int]]()
    while left:
        best = max(left, key=lambda found: len(found - seen))
        left.remove(best)
        order.append(best)
        seen |= best
    return order


def average(scores: Sequence[dict[str, float]]) -> dict[str, float]:
    return {metric: fmean(s[metric] for s in scores) for metric in METRICS}


def difference_interval(ours: Sequence[float], theirs: Sequence[float]) -> tuple[float, float]:
    """A 95% interval for the average difference between two systems on the same questions.

    A paired bootstrap: draw as many questions as there are, with repeats, many times, and
    see how much the average moves. If the interval contains 0, a different set of
    questions could have turned the result around.
    """
    differences = [a - b for a, b in zip(ours, theirs, strict=True)]
    draw = random.Random(0)  # noqa: S311 - a fixed seed, so that a report can be repeated
    means = sorted(fmean(draw.choices(differences, k=len(differences))) for _ in range(10_000))
    return means[250], means[-251]


# --- Report -------------------------------------------------------------------


def report(run: dict[str, Any]) -> str:
    """A run as Markdown tables."""
    configs = run["configs"]
    kinds = list(configs[0]["metrics_by_kind"])
    lines = [
        f"{run['golden_set']['question_count']} questions, {len(run['corpus'])} documents. "
        "Higher is better, 1 is perfect.",
        "",
        *_table(
            ["Chunker / search", "Chunks", *METRICS],
            [
                [c["name"], str(c["chunk_count"]), *(f"{c['metrics'][m]:.3f}" for m in METRICS)]
                for c in configs
            ],
        ),
        "",
        "nDCG@10 by kind of question:",
        "",
        *_table(
            ["Chunker / search", *kinds],
            [
                [c["name"], *(f"{c['metrics_by_kind'][kind]['ndcg@10']:.3f}" for kind in kinds)]
                for c in configs
            ],
        ),
        "",
        "Difference in nDCG@10 on the same questions. If the interval contains 0, this test "
        "set cannot tell the two apart.",
        "",
        *_table(["Comparison", "Difference", "95% interval"], _comparisons(configs)),
    ]
    return "\n".join(lines)


def _comparisons(configs: Sequence[dict[str, Any]]) -> list[list[str]]:
    """Hybrid against each single search, and the chunkers against each other."""
    scores = {c["name"]: [r["metrics"]["ndcg@10"] for r in c["results"]] for c in configs}
    chunkers = list(dict.fromkeys(c["chunker"]["name"] for c in configs))
    pairs = [(f"{c}/hybrid", f"{c}/{mode}") for c in chunkers for mode in ("semantic", "keyword")]
    pairs += [(f"{c}/hybrid", f"{chunkers[0]}/hybrid") for c in chunkers[1:]]
    rows = []
    for ours, theirs in pairs:
        low, high = difference_interval(scores[ours], scores[theirs])
        change = fmean(scores[ours]) - fmean(scores[theirs])
        rows.append([f"{ours} vs {theirs}", f"{change:+.3f}", f"{low:+.3f} to {high:+.3f}"])
    return rows


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    divider = ["---"] * len(header)
    return [f"| {' | '.join(row)} |" for row in (header, divider, *rows)]
