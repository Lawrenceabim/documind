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

    def embed_passages(self, texts: Sequence[str], titles: Sequence[str]) -> list[list[float]]:
        """Return one vector of length 1 per text, in order. A title can be empty."""
        ...

    def embed_question(self, text: str) -> list[float]:
        """Return a vector that is close to those of passages that answer the question."""
        ...


class GemmaEmbedder:
    """EmbeddingGemma 300M, run locally on the CPU (ADR 0013).

    Trained on more than 100 languages. A question in one finds passages in another. Text
    beyond 512 tokens (roughly 2,000 characters) is ignored. The model loads on first use.
    """

    name = "embeddinggemma-300m-q4"
    dimensions = 768
    # The model was trained with these words around every text.
    _PASSAGE = "title: {title} | text: {text}"
    _QUESTION = "task: search result | query: "
    _MAX_TOKENS = 512
    # Larger batches are no faster on a CPU, and need more memory.
    _BATCH_SIZE = 4

    def __init__(self, model_dir: Path) -> None:
        self._model_dir = model_dir

    def embed_passages(self, texts: Sequence[str], titles: Sequence[str]) -> list[list[float]]:
        return self._embed(
            [
                self._PASSAGE.format(title=title or "none", text=text)
                for text, title in zip(texts, titles, strict=True)
            ]
        )

    def embed_question(self, text: str) -> list[float]:
        [vector] = self._embed([self._QUESTION + text])
        return vector

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        """How many tokens the model reads for each text, without those it always adds."""
        encoded = self._tokenizer.encode_batch(
            list(texts), add_special_tokens=False, padding=None, truncation=None
        )
        return [len(e.ids) for e in encoded]

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        # Texts of similar length together, because short ones are padded to the longest.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        vectors: dict[int, list[float]] = {}
        for start in range(0, len(order), self._BATCH_SIZE):
            batch = order[start : start + self._BATCH_SIZE]
            vectors.update(zip(batch, self._embed_batch([texts[i] for i in batch]), strict=True))
        return [vectors[i] for i in range(len(texts))]

    def _embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        encoded = self._tokenizer.encode_batch(list(texts))
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        [vectors] = self._session.run(
            ["sentence_embedding"], {"input_ids": ids, "attention_mask": mask}
        )
        rows = np.asarray(vectors)
        result: list[list[float]] = (rows / np.linalg.norm(rows, axis=1, keepdims=True)).tolist()
        return result

    @cached_property
    def _tokenizer(self) -> CompiledTokenizer:
        tokenizer = Tokenizer.from_file(str(self._file("tokenizer.json")))
        tokenizer.truncation = Truncation(max_length=self._MAX_TOKENS)
        tokenizer.padding = Padding()  # to the longest text in the batch
        return tokenizer.compile()

    @cached_property
    def _session(self) -> onnxruntime.InferenceSession:
        self._file("model_q4.onnx_data")  # the weights, which the runtime opens by itself
        options = onnxruntime.SessionOptions()
        # Gives memory back after a long document instead of keeping the peak.
        options.enable_cpu_mem_arena = False
        return onnxruntime.InferenceSession(
            str(self._file("model_q4.onnx")), options, providers=["CPUExecutionProvider"]
        )

    def _file(self, name: str) -> Path:
        path = self._model_dir / name
        if not path.is_file():
            raise FileNotFoundError(
                f"{path} is missing. Download it with: python -m rag.model_download DIRECTORY"
            )
        return path
