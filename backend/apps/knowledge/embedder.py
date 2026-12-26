from functools import lru_cache
from pathlib import Path

from django.conf import settings

from rag.embedding import MiniLmEmbedder


@lru_cache(maxsize=1)
def get_embedder() -> MiniLmEmbedder:
    """The embedder shared by indexing and search, which must use the same model."""
    return MiniLmEmbedder(Path(settings.EMBEDDING_MODEL_DIR))
