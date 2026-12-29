# ADR 0013: Search in many languages

- Status: Accepted
- Date: 2026-12-28
- Supersedes: the model chosen in [ADR 0006](0006-local-embedding-model.md). The reasons there for running it locally still hold.

## Context

DocuMind was built for English. The embedding model knew only English, and keyword search used English word endings for every document. German questions about German documents scored 0.27 (nDCG@10), and English ones about English documents 0.60. German questions about English documents scored 0.08.

It should work well in German, not get worse in English, stay free and local, and not be tied to two languages. It has to fit on a PC next to the language model, which already needs about 4 GB.

## Embedding model

Six models were asked the same questions, with paragraph passages and search by meaning alone (nDCG@10):

| Model | Download | English | German | German questions, English documents | Licence |
| --- | --- | --- | --- | --- | --- |
| all-MiniLM-L6-v2 (before) | 80 MB | 0.600 | 0.210 | 0.076 | Apache 2.0 |
| **EmbeddingGemma 300M, 4 bits** | 217 MB | **0.803** | **0.638** | **0.766** | Gemma terms |
| Bekko a25m | 234 MB | 0.691 | 0.550 | 0.472 | MIT |
| Bekko a8m | 164 MB | 0.610 | 0.447 | 0.310 | MIT |
| multilingual-e5-small, 8 bits | 135 MB | 0.556 | 0.511 | 0.319 | MIT |
| Granite 97M multilingual R2, 8 bits | 124 MB | 0.501 | 0.424 | 0.374 | Apache 2.0 |

The compressed builds of the last two may score lower than the full ones, which were not tried. Granite does much better in its makers' own benchmark.

**Decision: EmbeddingGemma 300M**, compressed to 4 bits, through ONNX Runtime as before. The download is pinned to one commit and checked against SHA-256 hashes.

- It gives 768 numbers per passage. They are stored in half precision (`halfvec`), so a passage takes the same space as before. Shortening them to 384 costs 0.05 in English and 0.08 across languages.
- It wants different words in front of questions and passages, so the `Embedder` protocol has a method for each.

## Keyword search

| Option | For | Against |
| --- | --- | --- |
| One language setting per knowledge base | Simple and predictable | One more thing to choose, and wrong for mixed collections |
| No language rules at all | Works the same everywhere | "refunds" no longer finds "refund" |
| **Detect the language of each document** | Nothing to choose; mixed collections work | A new dependency; can be wrong for very short documents |

**Decision:** `py3langid` detects the language when a document is indexed. Postgres then uses its rules for that language: word endings and filler words. A question is prepared once per language, and each passage is compared with the version for its own language, so nobody has to say which language a question is in.

29 language codes have rules (`apps/knowledge/keywords.py`). Any other language, or a text too short to tell, is matched word for word. To add a language that Postgres knows, add a line there.

PDF files mark a word that was broken at the end of a line with a soft hyphen. The two German test documents have 254 of them. They are now joined, because "unterneh-" and "merische" find nothing.

## Combining the two

With the new model, giving both searches the same weight made hybrid search clearly worse than search by meaning alone. Keyword search also matches unimportant words. Its rankings now count one tenth as much (nDCG@10):

| Weight of keyword search | English | German | German questions, English documents |
| --- | --- | --- | --- |
| 1 (before) | 0.685 | 0.497 | 0.694 |
| 0.5 | 0.712 | 0.528 | 0.720 |
| 0.2 | 0.754 | 0.572 | 0.741 |
| **0.1** | 0.760 | 0.609 | 0.745 |
| 0 (meaning only) | 0.803 | 0.631 | 0.766 |

Meaning alone scores highest on these questions. Keyword search was kept at a low weight because the test documents are laws and guides. They have few part numbers, names or codes, which a model for meaning handles badly. This is a judgement, not a measured gain. The weight was chosen on the same questions that it is reported on. This table was made with a similarity cut-off of 0.25, so the final numbers differ a little.

## Answers

The language model is unchanged. Its instructions now say to answer in the language of the question and never to translate a quote. `manage.py evaluate_answers` with the final version:

| Questions / documents | With an answer | Without an answer |
| --- | --- | --- |
| German / German GDPR and NIS2 | 10 of 12 right, 2 wrong | 8 of 8 refused |
| German / English, made-up company | 12 of 12 right | 8 of 8 refused |
| English / English, made-up company | 19 of 20 right, 1 wrong (before: 20) | 13 of 16 refused (before: 14) |
| English / English GDPR, NIS2 and NIST | 11 of 12 right, 1 "I don't know" (before: 8) | 10 of 10 refused (before: 10) |

Both wrong German answers quote the document correctly but pick the wrong line: the date from which NIS2 applies instead of the date to adopt it, and the fine for essential entities instead of important ones.

## Consequences

- German, English and mixed collections work, and a question in one language finds passages in another. [The results](../evaluation.md) have the details.
- Only German and English are measured. The model's makers trained it on more than 100 languages, so others should work too, but nobody has checked them here.
- German compounds are not split: a keyword search for "Frist" does not find "Kündigungsfrist". Search by meaning covers much of this. Chinese, Japanese and Thai have no spaces between words, so there only search by meaning helps.
- Indexing is slower: about 13 passages a second on 4 CPU cores. The 88 pages of the German GDPR take about a minute.
- The API and the worker each hold a copy of the model, about 0.5 GB. The worker now indexes one document at a time, which keeps it to two copies.
- Indexing uses every CPU core, and so does the language model. With equal shares, the model read about 37 tokens a second instead of 96 while a document was being indexed, and wrote 0.3 to 0.7 instead of 8. The worker therefore gets a small CPU share (`cpu_shares: 64`, where the default is 1024), which brings the model back to 87 and 7. The limit only counts when the CPU is busy: indexing runs at full speed otherwise, and nearly stops while an answer is being written.
- The upgrade indexes every document again. Until that is done, a document is only found by keyword.
- **The model has its own licence**, the [Gemma terms](https://ai.google.dev/gemma/terms). They allow free and commercial use but forbid some uses, so it is not open source in the strict sense. This repository downloads the model and does not contain it. Bekko a25m (MIT) is the best alternative without such terms.
- Results below a similarity of 0.2 are dropped. Unrelated questions sometimes score a little higher, so search can return a few weak results for nonsense.

## Revisit when

Someone needs a language that search handles badly, keyword search learns to tell important words from unimportant ones, or a smaller model scores as well.
