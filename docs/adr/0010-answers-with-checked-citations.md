# ADR 0010: Answer with a small local model, and check every quote in code

- Status: Accepted
- Date: 2026-12-28

## Context

DocuMind should answer a question from the documents, show where each sentence comes from, and say so when the documents do not contain the answer. Language models make things up, and a made-up source looks as good as a real one. Documents may be confidential, may contain text written to mislead a model, and anyone should be able to run DocuMind without an account or a bill.

## Options for the model

| Option | For | Against |
| --- | --- | --- |
| Small model on the same computer | Free; no account; passages stay on the machine | Slow without a graphics card; needs about 4 GB of memory; weaker than large models |
| Hosted model with a free plan | Better and faster | Needs an account and a key; sends passages to a third party; free plans have limits and change |
| Paid hosted model | Best answers | Costs money per question; also sends passages out |

## Options for citations

| Option | For | Against |
| --- | --- | --- |
| Ask for `[1]` markers in free text | Simple | The number can be wrong, or point to a passage that does not support the sentence |
| Each statement names a passage and quotes the words that prove it | Code can check the quote | A few more words to generate; an answer with one inexact quote is lost |
| A second model judges whether the source supports the answer | Can also catch a wrong conclusion | Doubles the waiting time; the judge can be wrong too |

## Decision

**Model:** Qwen3.5 4B (Apache 2.0 licence), compressed to 2.7 GB, run by llama.cpp in its own container. The code only knows the OpenAI-style chat API, so another local or hosted model is a change of settings.

**Citations:** search finds 8 passages. The model replies in JSON with a list of statements, each with a passage number and an exact quote. llama.cpp only lets it produce that format. Code then checks that the passage exists and contains the quote, comparing words and numbers but not line breaks or punctuation. Two leftovers of PDF text may be missing from a quote: the number of a footnote right after a word ("ended.43"), and a hyphen at the end of a line. The reader gets the quote as the document has it, footnote number included. If one quote fails, the whole answer is thrown away, because dropping one sentence can change what the rest means.

**"I don't know"** has three causes, and the API says which: search found nothing, so the model is not asked; the model returned no statements; or its citations failed the check.

**Containment:** the model server has no internet access, no database, no passwords and a read-only file system. The model has no tools. Passages are passed as JSON strings, so text in one cannot pose as another passage or as the question. The download is checked against a pinned SHA-256.

**No open transaction while the model writes.** Search runs in a short transaction, which ends before the slow part. Otherwise each waiting question would hold a database connection.

## How the model was chosen

Five free models were asked the same 36 questions about a made-up company, with the same passages and instructions, on 4 CPU cores. "Rejected" means the quote check threw the answer away.

| Model | 20 with an answer: right | 16 without an answer: refused | Rejected | Median time |
| --- | --- | --- | --- | --- |
| **Qwen3.5 4B** | 19 | **15** | 0 | 11 s |
| Qwen3.5 2B | 19 | 11 | 0 | 7 s |
| Gemma 4 E2B | 20 | 6 | 0 | 6 s |
| Granite 4.0 Micro 3B | 16 | 11 | 2 | 11 s |
| Llama 3.2 3B | 14 | 1 | 10 | 12 s |

Small differences here mean little. Refusing is what separates them. Asked for the length of the trial period, which no document mentions, Qwen3.5 2B answered with the notice period and quoted it correctly.

The instructions were written with Qwen3.5 4B, so another model might do better with its own. "Right" was checked with word patterns, which can be fooled: Qwen3.5 2B counts as right on one question that it answered with "it is unclear". Claude, an AI model, wrote the questions, and no person has checked them.

## How well it works

`manage.py evaluate_answers` asks the final version 58 questions:

| Documents | With an answer | Without an answer |
| --- | --- | --- |
| Made-up company, 4 short files | 20 of 20 right | 14 of 16 refused |
| GDPR, NIS2 and two NIST publications | 8 of 12 right, 1 wrong, 3 "I don't know" | 10 of 10 refused |

- **The three answers it should not have given up on** were lost in search. The passage with the answer was not among the 8, or was cut in the wrong place.
- **The wrong one** gave the date from which NIS2 applies instead of the date by which countries must adopt it.
- **The two it should have refused:** it gave the price of a large espresso for a medium one, and wrote a sentence to say that a salary is not specified.

The instructions were changed once after a first run on the same questions, in which three good answers were rejected because the model shortened its quotes. Fresh questions may therefore score lower.

## Consequences

- The quote check proves that the words are in the document. It does not prove that the statement follows from them. The espresso price above is an example: the quote is real, the conclusion is not.
- Footnotes used to cost good answers. A PDF glues their numbers to words, models leave them out when they quote, and the check then refused the quote. On a made-up German text with footnotes, Qwen3.5 4B gave four answers that were all refused for this; now all four pass. A number that belongs to a word without a space, as in "Level3", can be left out too, but the quote shown still has it. A number after a space, a decimal or a different number has to match as before.
- A document can still lie. If someone uploads one with false facts, the answer repeats them, with that document as the source. An instruction hidden in a document can spoil an answer, but it cannot reach other data or do anything else.
- An answer takes about 10 to 60 seconds on 4 CPU cores. Questions take turns.
- The model is a 2.7 GB download on first start, and needs about 4 GB of free memory. `LLM_MODEL=qwen3.5-2b` halves both, and answers more questions it should refuse. Upload and search work without either.
- Answers are not stored, and neither questions nor passages are written to DocuMind's log.
- An answer can only be as good as search. If the right passage is not among the 8, the honest result is "I don't know".

## Revisit when

A reranker or a better search changes which passages the model gets, answers need to be faster, or the check should also cover whether a statement follows from its quote.
