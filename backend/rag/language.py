"""Recognises the language of a text, so that keyword search can use its grammar."""

from collections.abc import Collection
from functools import lru_cache

import py3langid
from py3langid.langid import MODEL_FILE, LanguageIdentifier

# With a few words any guess is a coin toss, and it often lands on an unrelated language.
_MIN_LETTERS = 20

# In 263 questions and search words in English and German, no guess above this was wrong.
_CERTAIN = 0.9


def detect_language(text: str) -> str | None:
    """The ISO 639-1 code of the main language, such as "de". None if there is too little text.

    It runs locally and knows 97 languages. A text in several languages counts as the one
    it has most of.
    """
    if sum(map(str.isalpha, text)) < _MIN_LETTERS:
        return None
    code, _ = py3langid.classify(text)
    return str(code)


def certain_language(text: str, languages: Collection[str]) -> str | None:
    """Which of these languages a question is in, or None if that is not certain."""
    everything = _identifier(None)
    code, confidence = _identifier(frozenset(languages)).classify(text)
    # A text in another language must not count as the one of these that looks most like it.
    if confidence < _CERTAIN or everything.classify(text)[0] != code:
        return None
    return str(code)


@lru_cache(maxsize=2)
def _identifier(languages: frozenset[str] | None) -> LanguageIdentifier:
    identifier = LanguageIdentifier.from_model_file(MODEL_FILE, norm_probs=True)
    identifier.set_languages(languages)
    return identifier
