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

**Citations:** search finds 8 passages. The model replies in JSON with a list of statements, each with a passage number and an exact quote. llama.cpp only lets it produce that format. Code then checks that the passage exists and contains the quote, comparing words and numbers but not line breaks or punctuation. The reader gets the quote as the document has it. If one quote fails, the whole answer is thrown away, because dropping one sentence can change what the rest means.

**"I don't know"** has three causes, and the API says which: search found nothing, so the model is not asked; the model returned no statements; or its citations failed the check.

**Containment:** the model server has no internet access, no database, no passwords and a read-only file system. The model has no tools. Passages are passed as JSON strings, so text in one cannot pose as another passage or as the question. The download is checked against a pinned SHA-256.

**No open transaction while the model writes.** Search runs in a short transaction, which ends before the slow part. Otherwise each waiting question would hold a database connection.

## How the model was chosen

All were asked the same MADE_UP_COUNT questions about a made-up company, with the same passages and instructions, on 4 CPU cores. "Rejected" means the quote check threw the answer away.

RESULTS_TABLE

Small differences here mean little. Refusing is what separates them: ADD_TEXT

## Consequences

- The quote check proves that the words are in the document. It does not prove that the statement follows from them. RESULT_LIMIT
- A document can still lie. If someone uploads one with false facts, the answer repeats them, with that document as the source. An instruction hidden in a document can spoil an answer, but it cannot reach other data or do anything else.
- An answer takes TIMES on 4 CPU cores. Questions take turns.
- The model is a 2.7 GB download on first start, and needs about 4 GB of free memory. `LLM_MODEL=qwen3.5-2b` halves both, and answers more questions it should refuse. Upload and search work without either.
- Answers are not stored, and neither questions nor passages are written to DocuMind's log.
- An answer can only be as good as search. If the right passage is not among the 8, the honest result is "I don't know".

## Revisit when

A reranker or a better search changes which passages the model gets, answers need to be faster, or the check should also cover whether a statement follows from its quote.
