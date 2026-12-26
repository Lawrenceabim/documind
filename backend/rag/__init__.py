"""The retrieval core: parsing, chunking and the search interface.

Plain Python with no Django imports (ADR 0001), so the evaluation runner can use
it directly. A test enforces this.
"""
