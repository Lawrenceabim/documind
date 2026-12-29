# ADR 0017: Search a document on its own when the question names it

- Status: Accepted
- Date: 2026-12-29

## Context

"DORA Article 30" did not find that article. The law never calls itself DORA, so its passages do not say which law they are from, and Article 30 of any other law looks just as good. The more documents a knowledge base has, the more this matters. The name is known: it is the file's name.

## Options

nDCG@10 of hybrid search, with the paragraph chunker and eight documents, unless stated. The German / German row is about the two German laws, and the last row about the first four documents:

| Questions | Before | Name in the vector of every passage | Search the named document too |
| --- | --- | --- | --- |
| 44 about the four new documents | 0.591 | 0.633 | **0.662** |
| 63 about the first four | 0.759 | 0.750 | **0.765** |
| 53 German / German | 0.663 | 0.641 | **0.667** |
| 36 German / English | 0.804 | 0.801 | **0.816** |

- **The name in every passage** also changes questions that name nothing, and most sets got a little worse. Every document has to be indexed again.
- **Searching the named document too** leaves all other questions exactly as they were, needs no new index, and works for documents that are already uploaded.
- **Telling the language model** would not help, because it only sees the passages that search found.

## Decision

If a question names a document, both searches also run on that document alone. Their results are merged with the usual ones and count as much. The other documents stay in the list, so a comparison or a wrong guess still works.

A question names a document if it contains:

- the file's whole name, such as "company handbook" for `company_handbook.txt`. Numbers are ignored, so "OWASP Top 10" names `owasp-top-10-2025.md`.
- its abbreviation, in either direction: "Digital Operational Resilience Act" for `dora.pdf`, or "CRA" for `Cyber Resilience Act.pdf`.

A name of one word needs more care, because `security.pdf` should not attract every question about security. It counts if the question has it in capitals ("DORA", "NIS2"), or if no other document in the knowledge base uses the word.

## Consequences

- [The results](../evaluation.md#questions-that-name-a-document) have the details.
- The language model gets no more text than before, so answers take as long as before.
- With ordinary words as file names (`security.pdf`, `risk.md`), no score got worse than without the change.
- **It depends on the file's name.** It does nothing for `scan_0418.pdf` or `CELEX_32022R2554.pdf`. A long name has to be in the question as a whole, apart from its numbers.
- An abbreviation is only matched to its words if they start with capitals: "Cyber Resilience Act", not "cyber resilience act".
- Naming the document does not always find the right article in it. Numbers of articles are still a weak point.

## Revisit when

Users ask for documents by a title that is not the file's name. The title inside the document would be the next thing to use.
