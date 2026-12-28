# Measuring search quality

Search is judged with 63 test questions about four public documents: the GDPR, the NIS2 directive, the NIST Cybersecurity Framework 2.0 and NIST's incident response guide ([sources and licences](../backend/evaluation/corpus-sources.md)). For each question we know which passages answer it, so we can count how often search finds them.

## Run it

With the stack running:

```bash
docker compose exec api python manage.py evaluate_retrieval
```

It takes about a minute or two and prints the tables below. It works in a temporary organisation inside a database transaction that is always rolled back, so your own knowledge bases are neither used nor changed. Add `--output evaluation/run.json` to save every result, or `--golden-set` and `--corpus` to use your own questions and documents.

## Results, 26 December 2026

The website shows these too, with every question, under **Search quality**. It reads `evaluation/baseline.json`.

nDCG@10 is the main score. 1 is perfect.

| Chunker / search | Chunks | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 1773 | 0.200 | 0.698 | 0.794 | 0.543 | 0.602 |
| paragraph / semantic | 1773 | 0.206 | 0.794 | 0.810 | 0.530 | 0.599 |
| paragraph / keyword | 1773 | 0.152 | 0.540 | 0.603 | 0.421 | 0.465 |
| window / hybrid | 772 | 0.225 | 0.714 | 0.810 | 0.573 | 0.630 |
| window / semantic | 772 | 0.235 | 0.825 | 0.841 | 0.607 | **0.665** |
| window / keyword | 772 | 0.184 | 0.603 | 0.619 | 0.462 | 0.501 |

nDCG@10 by kind of question:

| Chunker / search | exact (15) | direct (18) | everyday (18) | short (12) |
| --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 0.751 | 0.778 | 0.282 | 0.631 |
| paragraph / semantic | 0.552 | 0.757 | 0.385 | 0.741 |
| paragraph / keyword | 0.631 | 0.732 | 0.068 | 0.453 |
| window / hybrid | **0.837** | **0.792** | 0.217 | 0.746 |
| window / semantic | 0.662 | 0.769 | **0.451** | **0.835** |
| window / keyword | 0.775 | 0.692 | 0.069 | 0.518 |

- **exact** names an article or identifier: "GV.SC-07".
- **direct** uses the document's own words: "What are the four CSF Tiers?"
- **everyday** uses other words: "How do I make a firm stop sending me adverts?"
- **short** is one word, which the documents may not use: "minors".

Difference in nDCG@10 on the same questions:

| Comparison | Difference | 95% interval |
| --- | --- | --- |
| paragraph: hybrid vs semantic | +0.003 | -0.073 to +0.078 |
| paragraph: hybrid vs keyword | +0.137 | +0.056 to +0.217 |
| window: hybrid vs semantic | -0.036 | -0.118 to +0.046 |
| window: hybrid vs keyword | +0.129 | +0.061 to +0.202 |
| hybrid: window vs paragraph | +0.028 | -0.037 to +0.094 |

### What this shows

- **Hybrid search does not beat semantic search here.** It is level with the paragraph chunker and slightly behind with the window chunker, by less than these questions can prove. It clearly beats keyword search.
- **The average hides a trade.** Hybrid is better when a question names something exactly, and worse when it is in everyday words. Keyword search then matches unimportant words, and Reciprocal Rank Fusion trusts both lists equally, so its bad results push out good ones.
- **Everyday questions are the weakest kind** in every configuration. One-word searches were expected to be, but do better.
- The window chunker scores higher on average, but the interval includes 0. Its passages are almost three times as long, which makes it easier for one to contain the answer and leaves a reader more to read.

## Changes measured so far

nDCG@10 with the paragraph chunker, on the same 63 questions:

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

The 95% interval comes from a paired bootstrap: draw 63 questions at random with repeats, 10,000 times, and see how much the difference moves. If the interval contains 0, other questions could have reversed the result.

## How the questions were made

Claude, an AI model, wrote the questions, reference answers and quotes while reading the documents, before running any search on them. **No person has checked them yet.** The code checks that each quote is in the document exactly once and on the stated page. It cannot check that a quote answers the question.

The same fact often appears twice, for example in a recital and in an article of the GDPR. After a first run, Claude read top results from all six configurations that were not in the answer key. Passages that did answer the question were added for every configuration alike, and two weak quotes were removed. This raised most scores a little and did not change which search came first. Articles and identifiers asked for by name were left out of this step.

Limits to keep in mind:

- 63 questions can show large differences, not small ones.
- The same author wrote the questions and knew how search works.
- A new search method may find good passages that nobody has marked yet. Repeat the second step before trusting a comparison with it.
- The documents are English legal and security texts. Other documents may behave differently.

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
