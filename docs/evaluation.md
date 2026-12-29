# Measuring search quality

Search is judged with 152 test questions about public documents. 63 are in English, about four documents: the GDPR, the NIS2 directive, the NIST Cybersecurity Framework 2.0 and NIST's incident response guide ([sources and licences](../backend/evaluation/corpus-sources.md)). 89 are in German: 53 about the German GDPR and NIS2, and 36 about the English documents. For each question we know which passages answer it, so we can count how often search finds them.

## Run it

With the stack running:

```bash
docker compose exec api python manage.py evaluate_retrieval
```

It takes about five minutes on 4 CPU cores and prints the tables below. [Development](development.md#measure-search-quality) has the commands for the German questions. It works in a temporary organisation inside a database transaction that is always rolled back, so your own knowledge bases are neither used nor changed. Add `--output evaluation/run.json` to save every result, or `--golden-set` and `--corpus` to use your own questions and documents.

## Results, 28 December 2026

The website shows the English results, with every question, under **Search quality**. It reads `evaluation/baseline.json`.

nDCG@10 is the main score. 1 is perfect. This is hybrid search with the paragraph chunker, which is what DocuMind uses:

| Questions / documents | Before | Now | 95% interval of the difference |
| --- | --- | --- | --- |
| English / English (63) | 0.603 | **0.760** | +0.069 to +0.243 |
| German / German (53) | 0.267 | **0.616** | +0.243 to +0.454 |
| German / English (36) | 0.078 | **0.745** | +0.535 to +0.791 |

"Before" is the English embedding model and English keyword rules. "Now" is a multilingual model, keyword rules for the language of each document, and less weight for keyword search ([ADR 0013](adr/0013-search-in-many-languages.md)).

### English questions

| Chunker / search | Chunks | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 1774 | 0.270 | 0.913 | 0.944 | 0.702 | 0.760 |
| paragraph / semantic | 1774 | 0.263 | 0.897 | 0.944 | 0.763 | 0.803 |
| paragraph / keyword | 1774 | 0.152 | 0.540 | 0.603 | 0.421 | 0.465 |
| window / hybrid | 824 | 0.270 | 0.889 | 0.937 | 0.725 | 0.777 |
| window / semantic | 824 | 0.273 | 0.921 | 0.937 | 0.728 | 0.780 |
| window / keyword | 824 | 0.178 | 0.540 | 0.635 | 0.453 | 0.496 |

nDCG@10 by kind of question:

| Chunker / search | exact (15) | direct (18) | everyday (18) | short (12) |
| --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 0.792 | 0.851 | 0.666 | 0.725 |
| paragraph / semantic | 0.801 | 0.842 | 0.779 | 0.781 |
| paragraph / keyword | 0.631 | 0.732 | 0.068 | 0.453 |
| window / hybrid | 0.783 | 0.893 | 0.677 | 0.746 |
| window / semantic | 0.772 | 0.873 | 0.707 | 0.760 |
| window / keyword | 0.730 | 0.696 | 0.064 | 0.553 |

- **exact** names an article or identifier: "GV.SC-07".
- **direct** uses the document's own words: "What are the four CSF Tiers?"
- **everyday** uses other words: "How do I make a firm stop sending me adverts?"
- **short** is one word, which the documents may not use: "minors".

### German questions, German documents

The official German texts of the GDPR and NIS2.

| Chunker / search | Chunks | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 1544 | 0.204 | 0.774 | 0.830 | 0.545 | 0.616 |
| paragraph / semantic | 1544 | 0.211 | 0.792 | 0.830 | 0.575 | 0.638 |
| paragraph / keyword | 1544 | 0.094 | 0.377 | 0.528 | 0.264 | 0.326 |
| window / hybrid | 948 | 0.196 | 0.774 | 0.887 | 0.516 | 0.607 |
| window / semantic | 948 | 0.196 | 0.792 | 0.868 | 0.528 | 0.612 |
| window / keyword | 948 | 0.091 | 0.396 | 0.472 | 0.271 | 0.319 |

nDCG@10 by kind of question:

| Chunker / search | exact (11) | direct (14) | everyday (18) | short (10) |
| --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 0.718 | 0.670 | 0.612 | 0.435 |
| paragraph / semantic | 0.745 | 0.644 | 0.678 | 0.440 |
| paragraph / keyword | 0.453 | 0.554 | 0.045 | 0.371 |
| window / hybrid | 0.662 | 0.702 | 0.554 | 0.507 |
| window / semantic | 0.704 | 0.759 | 0.497 | 0.510 |
| window / keyword | 0.285 | 0.496 | 0.127 | 0.453 |

### German questions, English documents

The direct and everyday questions from the English set, in German, with the same right answers.

| Chunker / search | Chunks | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 1774 | 0.228 | 0.847 | 0.875 | 0.704 | 0.745 |
| paragraph / semantic | 1774 | 0.228 | 0.847 | 0.875 | 0.732 | 0.766 |
| paragraph / keyword | 1774 | 0.017 | 0.083 | 0.111 | 0.049 | 0.064 |
| window / hybrid | 824 | 0.228 | 0.806 | 0.889 | 0.621 | 0.686 |
| window / semantic | 824 | 0.228 | 0.806 | 0.889 | 0.621 | 0.686 |
| window / keyword | 824 | 0.028 | 0.083 | 0.111 | 0.054 | 0.068 |

### What this shows

- **German works, and English got better too.** The largest gain is in everyday questions, which were the weakest kind: 0.28 to 0.67 in English and 0.02 to 0.61 in German.
- **A question finds passages in another language**, about as well as in its own. Keyword search cannot do that, so this comes from the embedding model alone.
- **German is still behind English** (0.616 and 0.760). The questions and documents differ, and nobody has looked yet for right passages missing from the German answer key, so part of the gap may come from the test. One-word German searches are the weakest kind.
- **Hybrid search does not beat semantic search.** With the paragraph chunker it is behind by 0.043 in English (interval -0.078 to -0.009). ADR 0013 says why keyword search was kept.
- **The two chunkers are level.** No interval between them excludes 0.

## Earlier changes

Measured on 26 December with the English model. nDCG@10 with the paragraph chunker, on the same 63 questions:

| Change | Hybrid | Semantic | Keyword | Passages that start with a small letter |
| --- | --- | --- | --- | --- |
| First baseline: long text is cut at line ends | 0.583 | 0.601 | 0.467 | 1,439 of 1,817 |
| **Long text is cut between sentences (kept)** | 0.602 | 0.599 | 0.465 | 151 of 1,773 |
| Also guess paragraphs from line lengths in PDFs | 0.574 | 0.556 | 0.434 | not recorded, of 2,472 |
| Also guess paragraphs, then join short ones | 0.556 | 0.588 | 0.464 | not recorded, of 2,004 |

A small letter usually means that the passage starts in the middle of a sentence. PDF text has no blank lines between paragraphs, so the chunker used to cut it at the end of a line.

**No row is a proven gain or loss in ranking.** For hybrid search, the interval for the kept change is -0.046 to +0.087. It was kept because passages now read as whole sentences, which matters when they are quoted as sources, and because it is the simplest of the three. Guessing paragraphs needs more code, makes many short passages and showed no benefit.

Not fixed: some passages still end with the heading of the next article, separated from its text.

Behind the averages, exact questions gained with hybrid search (0.558 to 0.751) and direct ones lost (0.873 to 0.778). With 15 and 18 questions, neither is certain.

These three variants are the only ones tried. Trying many and keeping the best would fit the settings to these questions instead of improving search.

## The metrics

Search returns a ranked list, best first. "@10" means that only the first 10 results count.

| Metric | Question it answers | Example: the only right passage is third |
| --- | --- | --- |
| Precision@5 | How much of the top 5 is useful? | 1 of 5 = 0.2 |
| Recall@5, Recall@10 | How much of what I need is there at all? | 1 of 1 = 1 |
| MRR@10 | How far down is the first useful result? | 1/3 = 0.33 |
| nDCG@10 | How close is the order to the best possible one? | 1/log2(4) = 0.5 |

MRR and nDCG are averages over all questions. Most questions have only one or two right passages, so Precision@5 cannot come near 1. It is only useful for comparing configurations.

Recall matters most for a system that writes answers: it cannot use a passage that search did not find.

Two details differ from the simplest textbook versions, because the same fact often appears in several places. Recall counts facts, not passages. In nDCG a fact earns points once, so repeating it does not help.

The 95% interval comes from a paired bootstrap: draw as many questions as there are at random with repeats, 10,000 times, and see how much the difference moves. If the interval contains 0, other questions could have reversed the result.

## How the questions were made

Claude, an AI model, wrote the questions, reference answers and quotes while reading the documents, before running any search on them. **No person has checked them yet.** The code checks that each quote is in the document exactly once and on the stated page. It cannot check that a quote answers the question.

The same fact often appears twice, for example in a recital and in an article of the GDPR. After a first run, Claude read top results from all six configurations that were not in the answer key. Passages that did answer the question were added for every configuration alike, and two weak quotes were removed. This raised most scores a little and did not change which search came first. Articles and identifiers asked for by name were left out of this step.

Limits to keep in mind:

- 36 to 63 questions can show large differences, not small ones.
- The same author wrote the questions and knew how search works.
- A new search method may find good passages that nobody has marked yet. Repeat the second step before trusting a comparison with it.
- The German questions have not had the second step yet, so their scores may be too low.
- The multilingual model was chosen, and the weight of keyword search set, on these same questions.
- The documents are legal and security texts in English and German. Other documents may behave differently.

## File formats

Both formats are JSON and have a `format_version`. A change that would break a reader raises it. New fields can appear without that, so ignore fields you do not know.

### Golden set

[`golden-set.json`](../backend/evaluation/golden-set.json), [schema](../backend/evaluation/schemas/golden-set.schema.json)

```json
{
  "id": "everyday-02",
  "kind": "everyday",
  "question": "We got hacked and customer details leaked. How long do we have to tell the regulator?",
  "answer": "72 hours where feasible.",
  "facts": [
    { "quotes": [ { "document": "gdpr.pdf", "page": 52, "quote": "In the case of a personal data breach, ..." } ] }
  ]
}
```

A question has one or more **facts**, and a good result list covers all of them. A fact has one or more **quotes**: every place that states it. Any one is enough. A chunk counts if it contains at least half of a quote. [ADR 0009](adr/0009-retrieval-evaluation.md) explains why quotes and not chunk ids.

### Retrieval run

[`baseline.json`](../backend/evaluation/baseline.json), [schema](../backend/evaluation/schemas/retrieval-run.schema.json)

This is the file for other tools, such as EvalForge. It holds:

- which golden set and documents were used, with SHA-256 hashes
- one entry per configuration, with its settings, average metrics and metrics per kind
- for each question, the ranked passages with document, position, pages, score and the facts each one states

A reader can therefore compute other metrics without running search again. The text of passages is not included.
