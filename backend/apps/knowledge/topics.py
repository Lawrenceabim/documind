"""Headings to suggest as a first question. They come from the documents, not from a model."""

from collections import defaultdict

from .models import Chunk, KnowledgeBase

TOPICS = 6
PER_DOCUMENT = 2
DOCUMENTS = 10
# The first pages are enough, so a long document costs no more than a short one.
CHUNKS_PER_DOCUMENT = 40
# Shorter is often a number, and longer is often a sentence that only looks like a heading.
LENGTHS = range(4, 71)


def find_topics(knowledge_base: KnowledgeBase) -> list[dict[str, str]]:
    """Call this inside the tenant's context."""
    chunks = (
        Chunk.objects.for_org(knowledge_base.organisation)
        .filter(knowledge_base=knowledge_base, position__lt=CHUNKS_PER_DOCUMENT)
        .order_by("-document__created_at", "document_id", "position")
        .values_list("document__name", "section_path")[: DOCUMENTS * CHUNKS_PER_DOCUMENT]
    )
    paths: defaultdict[str, list[list[str]]] = defaultdict(list)
    for name, path in chunks:
        if path:
            paths[name].append(path)

    topics = []
    for name, document_paths in paths.items():
        # The title of the whole document says little, so take the headings under it.
        parents = {heading for path in document_paths for heading in path[:-1]}
        headings = dict.fromkeys(
            path[-1]
            for path in document_paths
            if path[-1] not in parents and len(path[-1]) in LENGTHS
        )
        topics += [{"heading": h, "document_name": name} for h in list(headings)[:PER_DOCUMENT]]
    return topics[:TOPICS]
