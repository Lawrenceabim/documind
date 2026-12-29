"""Recognises a document that a question names: "DORA Article 30" means dora.pdf."""

import re
from pathlib import PurePath

# Shorter names, such as "a.txt", would match by accident.
_MIN_LETTERS = 3


def names_document(question: str, file_name: str) -> bool:
    """Whether the question contains the document's name, or its abbreviation.

    Numbers are ignored, so "OWASP Top 10" names owasp-top-10-2025.md. A name of one word
    has to be written like a name, or every question about security would name security.pdf.
    See `possible_name` for the rest.
    """
    asked, name = _words(question), _words(PurePath(file_name).stem)
    if sum(map(len, name)) < _MIN_LETTERS:
        return False
    if len(name) == 1:
        [word] = name
        # "DORA" or "NIS2", but also "Digital Operational Resilience Act".
        return word.upper() in asked or word.upper() in _initials(asked)
    initials = "".join(word[0] for word in name).upper()
    return _contains(asked, name) or (len(initials) >= _MIN_LETTERS and initials in asked)


def possible_name(question: str, file_name: str) -> str | None:
    """The document's one-word name, if the question has it in any spelling: "dora".

    It may be an ordinary word, which the caller has to rule out.
    """
    name = _words(PurePath(file_name).stem)
    if len(name) == 1 and len(name[0]) >= _MIN_LETTERS and _contains(_words(question), name):
        return name[0]
    return None


def _words(text: str) -> list[str]:
    return [word for word in re.findall(r"[^\W_]+", text) if not word.isdigit()]


def _initials(words: list[str]) -> str:
    """The first letters of capitalised words. A space for any other word breaks the run."""
    return "".join(word[0] if word[0].isupper() else " " for word in words)


def _contains(words: list[str], part: list[str]) -> bool:
    folded, wanted = [w.casefold() for w in words], [w.casefold() for w in part]
    return any(folded[i : i + len(wanted)] == wanted for i in range(len(folded)))
