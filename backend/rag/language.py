"""Recognises the language of a text, so that keyword search can use its grammar."""

import py3langid

# With a few words any guess is a coin toss, and it often lands on an unrelated language.
_MIN_LETTERS = 20


def detect_language(text: str) -> str | None:
    """The ISO 639-1 code of the main language, such as "de". None if there is too little text.

    It runs locally and knows 97 languages. A text in several languages counts as the one
    it has most of.
    """
    if sum(map(str.isalpha, text)) < _MIN_LETTERS:
        return None
    code, _ = py3langid.classify(text)
    return str(code)
