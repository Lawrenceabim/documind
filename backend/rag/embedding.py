"""Turns text into vectors, so that passages can be compared by meaning."""

import os
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import Protocol

import numpy as np
from tokenizers import CompiledTokenizer, Padding, Tokenizer, Truncation

# ONNX Runtime sends usage events to Microsoft unless this is set before it loads.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
import onnxruntime


class Embedder(Protocol):
    name: str
    dimensions: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector of length 1 per text, in order."""
        ...


class MiniLmEmbedder:
    """all-MiniLM-L6-v2, run locally on the CPU (ADR 0006).

    English only. Text beyond 256 tokens (roughly 1,000 characters) is ignored, so
    passages must be shorter than that. The model loads on first use.
    """

    name = "all-MiniLM-L6-v2"
    dimensions = 384
    _MAX_TOKENS = 256
    _BATCH_SIZE = 32

    def __init__(self, model_dir: Path) -> None:
        self._model_dir = model_dir

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._BATCH_SIZE):
            vectors.extend(self._embed_batch(texts[start : start + self._BATCH_SIZE]))
        return vectors

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        """How many tokens the model reads for each text, without the two it always adds."""
        encoded = self._tokenizer.encode_batch(
            list(texts), add_special_tokens=False, padding=None, truncation=None
        )
        return [len(e.ids) for e in encoded]

    def _embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        encoded = self._tokenizer.encode_batch(list(texts))
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        [tokens, *_] = self._session.run(
            None,
            {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
        )
        # The model was trained to represent a text by the average of its token
        # vectors. The mask leaves out the padding.
        weights = mask[:, :, np.newaxis]
        means = (np.asarray(tokens) * weights).sum(axis=1) / weights.sum(axis=1)
        unit = means / np.linalg.norm(means, axis=1, keepdims=True)
        result: list[list[float]] = unit.tolist()
        return result

    @cached_property
    def _tokenizer(self) -> CompiledTokenizer:
        tokenizer = Tokenizer.from_file(str(self._file("tokenizer.json")))
        tokenizer.truncation = Truncation(max_length=self._MAX_TOKENS)
        tokenizer.padding = Padding()  # to the longest text in the batch
        return tokenizer.compile()

    @cached_property
    def _session(self) -> onnxruntime.InferenceSession:
        return onnxruntime.InferenceSession(
            str(self._file("model.onnx")), providers=["CPUExecutionProvider"]
        )

    def _file(self, name: str) -> Path:
        path = self._model_dir / name
        if not path.is_file():
            raise FileNotFoundError(
                f"{path} is missing. Download it with: python -m rag.model_download DIRECTORY"
            )
        return path
