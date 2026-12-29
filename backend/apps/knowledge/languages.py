"""The languages a reader can choose for an answer.

Only languages that were tried with the real model are here (docs/evaluation.md). To add one, add
an entry, then run `manage.py evaluate_answers --questions
evaluation/answer-questions-any-language.json --language CODE` and read the answers.
"""

from dataclasses import dataclass

from rag.answering import NoAnswerReason


@dataclass(frozen=True)
class AnswerLanguage:
    english_name: str  # for the model, whose instructions are in English
    nothing_found: str
    not_in_passages: str
    failed_checks: str

    def message(self, reason: NoAnswerReason) -> str:
        return {
            NoAnswerReason.NOTHING_FOUND: self.nothing_found,
            NoAnswerReason.NOT_IN_PASSAGES: self.not_in_passages,
            NoAnswerReason.FAILED_CHECKS: self.failed_checks,
        }[reason]


# By ISO 639-1 code, so that a browser and `rag.language` know them too.
LANGUAGES = {
    "en": AnswerLanguage(
        "English",
        "I don't know. Nothing in these documents matches the question.",
        "I don't know. I could not find the answer in these documents.",
        "I don't know. I found something, but could not prove it with a quote from the "
        "documents. Try asking in other words.",
    ),
    "de": AnswerLanguage(
        "German",
        "Das weiß ich nicht. Nichts in diesen Dokumenten passt zu der Frage.",
        "Das weiß ich nicht. Ich konnte die Antwort in diesen Dokumenten nicht finden.",
        "Das weiß ich nicht. Ich habe etwas gefunden, konnte es aber nicht mit einem Zitat aus "
        "den Dokumenten belegen. Bitte formulieren Sie die Frage anders.",
    ),
    "pt": AnswerLanguage(
        "Portuguese",
        "Não sei. Nada nestes documentos corresponde à pergunta.",
        "Não sei. Não consegui encontrar a resposta nestes documentos.",
        "Não sei. Encontrei algo, mas não consegui comprová-lo com uma citação dos documentos. "
        "Tente perguntar com outras palavras.",
    ),
    "fr": AnswerLanguage(
        "French",
        "Je ne sais pas. Rien dans ces documents ne correspond à la question.",
        "Je ne sais pas. Je n'ai pas trouvé la réponse dans ces documents.",
        "Je ne sais pas. J'ai trouvé quelque chose, mais je n'ai pas pu le prouver par une "
        "citation des documents. Essayez de poser la question autrement.",
    ),
    "es": AnswerLanguage(
        "Spanish",
        "No lo sé. Nada en estos documentos coincide con la pregunta.",
        "No lo sé. No he podido encontrar la respuesta en estos documentos.",
        "No lo sé. He encontrado algo, pero no he podido demostrarlo con una cita de los "
        "documentos. Intente preguntarlo con otras palabras.",
    ),
    "it": AnswerLanguage(
        "Italian",
        "Non lo so. Nulla in questi documenti corrisponde alla domanda.",
        "Non lo so. Non sono riuscito a trovare la risposta in questi documenti.",
        "Non lo so. Ho trovato qualcosa, ma non sono riuscito a dimostrarlo con una citazione "
        "dai documenti. Provi a formulare la domanda in altro modo.",
    ),
    "nl": AnswerLanguage(
        "Dutch",
        "Dat weet ik niet. Niets in deze documenten past bij de vraag.",
        "Dat weet ik niet. Ik kon het antwoord niet vinden in deze documenten.",
        "Dat weet ik niet. Ik heb iets gevonden, maar kon het niet bewijzen met een citaat uit "
        "de documenten. Probeer de vraag anders te stellen.",
    ),
    "pl": AnswerLanguage(
        "Polish",
        "Nie wiem. Nic w tych dokumentach nie pasuje do pytania.",
        "Nie wiem. Nie udało mi się znaleźć odpowiedzi w tych dokumentach.",
        "Nie wiem. Znaleziono coś, ale nie udało się tego potwierdzić cytatem z dokumentów. "
        "Spróbuj zapytać innymi słowami.",
    ),
    "tr": AnswerLanguage(
        "Turkish",
        "Bilmiyorum. Bu belgelerde soruyla eşleşen bir şey yok.",
        "Bilmiyorum. Cevabı bu belgelerde bulamadım.",
        "Bilmiyorum. Bir şey buldum, ancak belgelerden bir alıntıyla kanıtlayamadım. "
        "Soruyu başka sözcüklerle sormayı deneyin.",
    ),
}
