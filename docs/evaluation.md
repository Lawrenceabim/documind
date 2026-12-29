# Measuring search quality

Search is judged with 152 test questions about public documents. 63 are in English, about four documents: the GDPR, the NIS2 directive, the NIST Cybersecurity Framework 2.0 and NIST's incident response guide ([sources and licences](../backend/evaluation/corpus-sources.md)). 89 are in German: 53 about the German GDPR and NIS2, and 36 about the English documents. For each question we know which passages answer it, so we can count how often search finds them.

Another 44 questions are about four [documents for the public demo](#documents-for-the-public-demo).

## Run it

With the stack running:

```bash
docker compose exec api python manage.py evaluate_retrieval
```

It takes about five minutes on 4 CPU cores and prints the tables below. [Development](development.md#measure-search-quality) has the commands for the German questions. It works in a temporary organisation inside a database transaction that is always rolled back, so your own knowledge bases are neither used nor changed. Add `--output evaluation/run.json` to save every result, or `--golden-set` and `--corpus` to use your own questions and documents. `--corpus` takes one or more folders, which are searched together.

## Results, 28 December 2026

The website shows the English results, with every question, under **Search quality**. It reads `evaluation/baseline.json`.

nDCG@10 is the main score. 1 is perfect. This is hybrid search with the paragraph chunker, which is what DocuMind uses:

| Questions / documents | English model | Multilingual model | 95% interval of the difference | With context |
| --- | --- | --- | --- | --- |
| English / English (63) | 0.603 | 0.760 | +0.069 to +0.243 | **0.778** |
| German / German (53) | 0.267 | 0.616 | +0.243 to +0.454 | **0.663** |
| German / English (36) | 0.078 | 0.745 | +0.535 to +0.791 | **0.804** |

The second step is a multilingual model, keyword rules for the language of each document, and less weight for keyword search ([ADR 0013](adr/0013-search-in-many-languages.md)). The third gives each passage its headings and page header ([ADR 0014](adr/0014-passages-that-know-their-document.md)). It was made for [forms and letters](#forms-and-letters), and its gain here is not proven.

Since 29 December, search also uses the [names of documents](#questions-that-name-a-document). With that, the three scores are 0.778, 0.667 and 0.816. The tables below include it.

### English questions

| Chunker / search | Chunks | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 1734 | 0.238 | 0.849 | 0.937 | 0.727 | 0.778 |
| paragraph / semantic | 1734 | 0.248 | 0.881 | 0.952 | 0.778 | 0.821 |
| paragraph / keyword | 1734 | 0.149 | 0.524 | 0.571 | 0.419 | 0.456 |
| window / hybrid | 799 | 0.311 | 0.921 | 0.952 | 0.700 | 0.763 |
| window / semantic | 799 | 0.302 | 0.921 | 0.952 | 0.711 | 0.771 |
| window / keyword | 799 | 0.184 | 0.556 | 0.667 | 0.455 | 0.504 |

nDCG@10 by kind of question:

| Chunker / search | exact (15) | direct (18) | everyday (18) | short (12) |
| --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 0.775 | 1.000 | 0.617 | 0.692 |
| paragraph / semantic | 0.766 | 1.000 | 0.728 | 0.758 |
| paragraph / keyword | 0.689 | 0.671 | 0.028 | 0.483 |
| window / hybrid | 0.872 | 0.866 | 0.585 | 0.738 |
| window / semantic | 0.872 | 0.831 | 0.618 | 0.785 |
| window / keyword | 0.762 | 0.686 | 0.057 | 0.583 |

- **exact** names an article or identifier: "GV.SC-07".
- **direct** uses the document's own words: "What are the four CSF Tiers?"
- **everyday** uses other words: "How do I make a firm stop sending me adverts?"
- **short** is one word, which the documents may not use: "minors".

### German questions, German documents

The official German texts of the GDPR and NIS2.

| Chunker / search | Chunks | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 1560 | 0.196 | 0.792 | 0.849 | 0.608 | 0.667 |
| paragraph / semantic | 1560 | 0.196 | 0.755 | 0.849 | 0.620 | 0.676 |
| paragraph / keyword | 1560 | 0.079 | 0.358 | 0.585 | 0.239 | 0.318 |
| window / hybrid | 930 | 0.226 | 0.774 | 0.868 | 0.555 | 0.632 |
| window / semantic | 930 | 0.208 | 0.736 | 0.830 | 0.578 | 0.639 |
| window / keyword | 930 | 0.087 | 0.396 | 0.491 | 0.280 | 0.330 |

nDCG@10 by kind of question:

| Chunker / search | exact (11) | direct (14) | everyday (18) | short (10) |
| --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 0.757 | 0.866 | 0.604 | 0.403 |
| paragraph / semantic | 0.738 | 0.804 | 0.691 | 0.400 |
| paragraph / keyword | 0.473 | 0.467 | 0.079 | 0.371 |
| window / hybrid | 0.692 | 0.798 | 0.581 | 0.423 |
| window / semantic | 0.596 | 0.776 | 0.686 | 0.412 |
| window / keyword | 0.368 | 0.568 | 0.051 | 0.458 |

### German questions, English documents

The direct and everyday questions from the English set, in German, with the same right answers.

| Chunker / search | Chunks | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 1734 | 0.244 | 0.889 | 0.889 | 0.789 | 0.816 |
| paragraph / semantic | 1734 | 0.233 | 0.861 | 0.861 | 0.801 | 0.818 |
| paragraph / keyword | 1734 | 0.017 | 0.083 | 0.083 | 0.061 | 0.066 |
| window / hybrid | 799 | 0.272 | 0.861 | 0.944 | 0.632 | 0.708 |
| window / semantic | 799 | 0.261 | 0.833 | 0.917 | 0.591 | 0.670 |
| window / keyword | 799 | 0.022 | 0.083 | 0.111 | 0.055 | 0.068 |

### What this shows

- **German works, and English got better too.** The largest gain is in everyday questions, which were the weakest kind: 0.28 to 0.62 in English and 0.02 to 0.60 in German.
- **A question finds passages in another language**, about as well as in its own. Keyword search cannot do that, so this comes from the embedding model alone.
- **German is still behind English** (0.667 and 0.778). The questions and documents differ, and nobody has looked yet for right passages missing from the German answer key, so part of the gap may come from the test. One-word German searches are the weakest kind.
- **Hybrid search does not beat semantic search.** With the paragraph chunker it is behind by 0.042 in English (interval -0.076 to -0.014). ADR 0013 says why keyword search was kept.
- **The two chunkers are level.** The largest difference is for German questions about English documents, where the paragraph chunker is ahead by 0.108 (interval -0.016 to +0.229). All three intervals include 0.

## Answers in a chosen language

The reader can choose the language of the answer. This was tried with Qwen3.5 4B: 8 questions in English and German, about documents in English and German, in each of 9 languages. Claude, an AI model, read every answer. No native speaker has checked them.

| | English, German, Portuguese, French, Spanish, Italian, Dutch | Polish, Turkish |
| --- | --- | --- |
| Right facts, where the documents have an answer | 49 of 49 | 13 of 14 |
| Refused, where they do not | 7 of 7 | 2 of 2 |
| Sentences | Readable, with small grammar mistakes | Some with invented or missing words |
| On the list | Yes | No |

- **Polish and Turkish were left out.** Asked about withdrawing consent, the model wrote a Polish word that does not exist, and in Turkish it lost the word "consent".
- **Asking in German and reading in English works.** On the 20 German questions about the made-up company, all 12 answers were right and all 8 questions without an answer were refused. `evaluate_answers` counts 7 of the 12 as wrong, because its patterns expect German words.
- **Single words can be off.** For "paid holiday" the German answer to an English question says "Feiertage" (public holidays) instead of "Urlaubstage". The quote below the answer shows the original.
- **The language is named twice,** in the instructions and after the question. Named only in the instructions, the model mixed languages: "Volledige tijdsemployees", "Herifull-time". That wording was chosen on some of these same questions, so others may do a little worse.

Without a choice, the model gets the same instructions as before, so the other results on this page still apply.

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

## Forms and letters

The test questions above are about laws and guides. A real insurance confirmation, a form with many short "Label: value" lines, showed a weakness that they do not ([ADR 0014](adr/0014-passages-that-know-their-document.md)). So a made-up document with the same structure was put next to four short files, with 12 questions that it answers and 2 that it does not:

| | Before | After |
| --- | --- | --- |
| The passage with the answer is among the 8 that the language model reads | 7 of 12 | 11 of 12 |
| Right answers from the language model | 7 of 12, and 2 wrong | 11 of 12 |
| Questions without an answer that it refused | 2 of 2 | 2 of 2 |

The change was made with this document in view, so the gain on other forms may be smaller. As a check, two more forms with other layouts, one of them in German, were written after the design was settled. Search already found all 13 answers in them before the change, and still does. They show that nothing broke, not that the change helps.

The same change on the larger question sets:

| Hybrid search, nDCG@10 | Before | After | 95% interval of the difference |
| --- | --- | --- | --- |
| 63 English questions, English documents | 0.760 | 0.778 | -0.049 to +0.082 |
| 53 German questions, German documents | 0.616 | 0.663 | -0.010 to +0.110 |
| 36 German questions, English documents | 0.745 | 0.804 | -0.061 to +0.175 |

None of these is a proven difference. DocuMind's language model reads 8 passages, and the share of answers among them went from 0.944 to 0.905 in the first set, from 0.830 to 0.849 in the second and from 0.847 to 0.861 in the third.

Answers were checked with fewer questions, because the language model is slow. On the made-up company files it got 19 of 20 right and refused 14 of 16. The wrong one read the right passage and drew the wrong conclusion. The 12 answerable questions about the EU and NIST documents were checked by search only: the words of the answer are among the 8 passages for all 12, and were for 11 before.

**Tried and left out,** all measured with the English-only model that was in use at first, unless stated:

- Rare-word weights in keyword search, without the context: 9 of the 12 answers among the 8, and hybrid nDCG@10 of 0.577 instead of 0.602 on the 63 questions.
- Context in the vectors of that older model: nDCG@10 of hybrid search fell to 0.550. The new model has a separate place for a title, and there the context helps.
- A ninth passage for the best keyword match, instead of the eighth place: one more answer in 152 questions, but every answer takes longer.

## Documents for the public demo

Measured on 29 December 2026. Visitors of a later public demo should be able to ask about cybersecurity law and standards. For that, four documents were added to the four English ones: DORA, the Cyber Resilience Act, the EU AI Act and the OWASP Top 10:2025. They are in `evaluation/corpus-demo`, with 44 questions of their own in `golden-set-demo.json`. The GitHub check and the website still use the first four documents only, so those scores stay comparable and the check takes no longer.

```bash
docker compose exec api python manage.py evaluate_retrieval --golden-set evaluation/golden-set-demo.json --corpus evaluation/corpus evaluation/corpus-demo
```

**The old questions, with twice as many documents.** Search now has 4,560 passages to choose from instead of 1,734. nDCG@10 with the paragraph chunker:

| Questions | Search | 4 documents | 8 documents | 95% interval of the difference |
| --- | --- | --- | --- | --- |
| 63 in English | hybrid (the default) | 0.778 | 0.759 | -0.054 to +0.012 |
| 63 in English | semantic | 0.821 | 0.778 | -0.077 to -0.014 |
| 63 in English | keyword | 0.456 | 0.419 | -0.068 to -0.011 |
| 36 in German | hybrid (the default) | 0.804 | 0.752 | -0.103 to -0.013 |

Search gets a little worse. The drop is not proven for English questions with the default search, but it is for German ones. The language model reads 8 passages, and they hold the full answer to 57 of the 63 English questions, before 58. Part of the drop comes from the test: some new passages answer an old question too, for example about backups, and the old answer key does not count them. It was left alone so that the results can be compared.

**The new questions,** with all eight documents:

| Chunker / search | Precision@5 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- | --- |
| paragraph / hybrid (the default) | 0.195 | 0.716 | 0.807 | 0.526 | 0.591 |
| paragraph / semantic | 0.195 | 0.716 | 0.739 | 0.565 | 0.606 |
| paragraph / keyword | 0.114 | 0.443 | 0.534 | 0.286 | 0.343 |
| window / hybrid | 0.168 | 0.659 | 0.773 | 0.485 | 0.554 |
| window / semantic | 0.159 | 0.614 | 0.705 | 0.465 | 0.523 |
| window / keyword | 0.127 | 0.500 | 0.591 | 0.322 | 0.386 |

That is clearly lower than for the old questions. The 8 passages hold the full answer to 34 of the 44. With the default search, nDCG@10 is 0.815 for questions about the OWASP Top 10, 0.639 for the AI Act, 0.489 for DORA and 0.420 for the Cyber Resilience Act (11 questions each).

**The main weakness was a law's name.** "DORA Article 30" did not find that article, because the text of DORA never uses the word "DORA". The 14 questions that name a law or a risk number scored 0.394, and the other 30 scored 0.683. The next section is about the fix. The tables above are from before it.

Claude wrote these questions, answers and quotes too, after reading the parts of the documents that they are about and before any search on them. **No person has checked them.** After the first run, Claude read top results of the paragraph chunker, added passages that answer a question and removed one weak quote, for all configurations alike. That raised the default search from 0.547 to 0.591. Questions that ask for an article or a number were left out of this step.

## Questions that name a document

Measured on 29 December 2026. When a question names a document, such as "DORA Article 30" for `dora.pdf`, search now also looks in that document alone ([ADR 0018](adr/0018-questions-that-name-a-document.md)). Hybrid search with the paragraph chunker, nDCG@10:

| Questions | Documents | Before | After | 95% interval of the difference | Better / worse |
| --- | --- | --- | --- | --- | --- |
| 44 about the new documents | 8 | 0.591 | **0.662** | +0.019 to +0.138 | 7 / 1 |
| 63 about the first four | 8 | 0.759 | 0.765 | 0.000 to +0.018 | 1 / 0 |
| 63 about the first four | 4 | 0.778 | 0.778 | no change | 0 / 0 |
| 53 German / German | 2 | 0.663 | 0.667 | 0.000 to +0.011 | 1 / 0 |
| 36 German / English | 4 | 0.804 | 0.816 | 0.000 to +0.036 | 1 / 0 |

Only the first row is a proven gain, and those questions had shown the problem in the first place. So Claude wrote 17 fresh ones after the design was settled, "What does Article 19 of DORA say?", for articles of the five laws, and counted how often the start of that article is among the 8 passages that the language model reads:

| | Before | After |
| --- | --- | --- |
| "What does Article 19 of DORA say?" | 6 of 17 | 12 of 17 |
| "dora article 19" | 5 of 17 | 9 of 17 |

No person has checked these either. They also show what is left: 5 of the 17 are still missed, although the question names the law and the article.

**It depends on the file's name.** With ordinary words as names, such as `security.pdf` and `risk.md`, no set scored lower than before the change, and the new questions gained nothing (0.591).

**Tried and left out:** the file's name in the vector of every passage. The new questions rose to 0.633, but the others fell or stayed level (0.759 to 0.750, 0.663 to 0.641, 0.804 to 0.801).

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
