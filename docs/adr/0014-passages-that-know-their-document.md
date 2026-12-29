# ADR 0014: Give each passage its context, and always keep the best keyword match

- Status: Accepted
- Date: 2026-12-28

## Context

A four-page insurance confirmation has the line "Duration of policy: 01.10.2026 - 30.09.2027". Asked for the duration of the policy, with the insurer's name in the question, DocuMind said "I don't know". The language model was not at fault: the passage with that line was not among the 8 that it reads. On a made-up copy of the document, with the same structure, it came 16th. Three things pushed it down:

- **It does not name the insurer.** The name was only in the footer, and in the dense legal text of the other pages.
- **The footer was part of the text.** It ended up in the middle of passages, glued page 1 to page 2, and matched every search for the insurer.
- **Every word counted the same.** "Insurance", which is in most passages, weighed as much in keyword search as "duration", which is in very few.

The multilingual model of ADR 0013 does not solve this by itself. With it, the passage still came after the first 8.

## Options

| Option | For | Against |
| --- | --- | --- |
| Give the language model more passages | Simple | Every answer gets slower, and 16 passages would take about twice as long to read |
| A reranker, a second model that sorts the results | Often a large gain | Another download and more memory and time on a small computer |
| A language model writes a summary for each passage | Works for any document | Hours of indexing on a CPU |
| **Context that the document already contains** | No extra model; costs nothing at search time | Only helps if the file has headings, or headers and footers |

## Decision

**Repeated headers and footers leave the text.** Lines at the top or bottom of a page that are also on one of the two pages before or after it are a header or footer. A line may differ in one number, if that number counts the pages. They are kept once, on the first page that has them, because they can be the answer to a question.

**Each passage gets a context:** its headings and the first 120 characters of the page's header and footer. The embedding model reads it as the title, keyword search reads it with the text, and the language model sees it beside the passage. A quote must still come from the passage itself.

**Rare words count for more** in keyword search, with the weight that BM25 uses, separately for each language.

**The best keyword match always has a place in hybrid results,** the last one if it does not earn a better one. One vector has to stand for all the facts in a form, so search by meaning can miss it.

**Two smaller repairs:** a colon no longer counts as the end of a sentence, because that parted "Payment method:" from its value. And a page's last line only runs on to the next page if it fills the width of the page.

## Consequences

- On the made-up copy, the passage with the answer is among the 8 for 11 of 12 questions. Before, it was for 7. [The results](../evaluation.md#forms-and-letters) have the details.
- The last place in a list can go to a keyword match that is not useful. In 152 test questions this cost one that the 8 would otherwise have covered.
- A header that is not repeated within two pages is not recognised, and neither is one on a single page.
- Names that are only in a picture, such as a logo, are still unknown to search.
- The file name is not part of the context. It made no difference on the made-up copy, and many files are called "scan_0418.pdf". Search now uses it in another way ([ADR 0017](0017-questions-that-name-a-document.md)).
- The upgrade indexes every document again.

## Revisit when

Questions still miss passages that a person finds quickly. A reranker is the next thing to try.
