"""Which of Postgres' text search configurations fits which language.

A configuration knows a language's word endings and filler words: with `german`,
"Einwilligungen" finds "Einwilligung" and "der" finds nothing.
"""

from rag.language import detect_language

# No endings and no filler words. Only the exact word is found, in any language.
ANY_LANGUAGE = "simple"

# By ISO 639-1 code. To support another language in keyword search, add it here and raise
# INDEX_VERSION. Search by meaning does not use this table.
CONFIGS = {
    "ar": "arabic",
    "ca": "catalan",
    "da": "danish",
    "de": "german",
    "el": "greek",
    "en": "english",
    "es": "spanish",
    "eu": "basque",
    "fi": "finnish",
    "fr": "french",
    "ga": "irish",
    "hi": "hindi",
    "hu": "hungarian",
    "hy": "armenian",
    "id": "indonesian",
    "it": "italian",
    "lt": "lithuanian",
    "nb": "norwegian",
    "ne": "nepali",
    "nl": "dutch",
    "nn": "norwegian",
    "no": "norwegian",
    "pt": "portuguese",
    "ro": "romanian",
    "ru": "russian",
    "sr": "serbian",
    "sv": "swedish",
    "ta": "tamil",
    "tr": "turkish",
}


def search_config_for(text: str) -> str:
    return CONFIGS.get(detect_language(text) or "", ANY_LANGUAGE)
