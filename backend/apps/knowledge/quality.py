"""Reads the published search quality run (docs/evaluation.md) for the website."""

import json
from functools import lru_cache
from statistics import fmean
from typing import Any

from django.conf import settings

from rag.evaluation import DEPTH, difference_interval, load_golden_set

FOLDER = settings.BASE_DIR / "evaluation"
# What search uses unless someone asks for another mode.
DEFAULT_CONFIG = "paragraph/hybrid"


@lru_cache(maxsize=1)
def search_quality() -> dict[str, Any]:
    """The run without its ranked passages, and what each question asked.

    The files only change with the code, so one calculation per process is enough.
    """
    run = json.loads((FOLDER / "baseline.json").read_text(encoding="utf-8"))
    golden_set = load_golden_set(FOLDER / "golden-set.json")
    if run["golden_set"]["sha256"] != golden_set.sha256:
        raise ValueError("baseline.json was made with other questions than golden-set.json")
    configs = run["configs"]
    default = next(config for config in configs if config["name"] == DEFAULT_CONFIG)
    by_question = [{r["question_id"]: r for r in config["results"]} for config in configs]
    return {
        "measured_at": run["created_at"],
        "depth": DEPTH,
        "documents": [document["document"] for document in run["corpus"]],
        "embedding_model": default["retriever"]["embedding_model"],
        "configs": [
            {
                "name": config["name"],
                "chunker": config["chunker"]["name"],
                "mode": config["retriever"]["mode"],
                "is_default": config is default,
                "chunk_count": config["chunk_count"],
                "median_latency_ms": config["median_latency_ms"],
                "metrics": config["metrics"],
                "ndcg_by_kind": {
                    kind: metrics["ndcg@10"] for kind, metrics in config["metrics_by_kind"].items()
                },
                "difference": None if config is default else _difference(config, default),
            }
            for config in configs
        ],
        "questions": [
            {
                "id": question.id,
                "kind": question.kind,
                "question": question.question,
                "answer": question.answer,
                "sources": [
                    {"document": fact[0].document, "page": fact[0].page} for fact in question.facts
                ],
                "ndcg": [results[question.id]["metrics"]["ndcg@10"] for results in by_question],
                "first_hit": [_first_hit(results[question.id]) for results in by_question],
            }
            for question in golden_set.questions
        ],
    }


def _difference(config: dict[str, Any], default: dict[str, Any]) -> dict[str, float]:
    ours, theirs = (
        [result["metrics"]["ndcg@10"] for result in c["results"]] for c in (config, default)
    )
    low, high = difference_interval(ours, theirs)
    return {"mean": fmean(ours) - fmean(theirs), "low": low, "high": high}


def _first_hit(result: dict[str, Any]) -> int | None:
    """The rank of the first useful passage, counted from 1."""
    return next((rank for rank, p in enumerate(result["passages"], 1) if p["facts"]), None)
