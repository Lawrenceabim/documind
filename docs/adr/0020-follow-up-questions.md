# ADR 0020: Turn a follow-up into a full question, and forget the rest

- Status: Accepted
- Date: 2026-12-30

## Context

People ask in steps: "How much can I spend on a hotel in Paris?", then "And in Lisbon?". DocuMind treated every question as the first one, so the second found nothing useful. Following a conversation must not weaken the rule that every answer rests on a checked quote ([ADR 0010](0010-answers-with-checked-citations.md)). It should also not store what people ask, and the public demo has only 100 requests a day to its language model.

## Options

| Option | For | Against |
| --- | --- | --- |
| Give the model that answers the whole conversation | One request | Search still gets "And in Lisbon?". An earlier answer can pass for a source, and a mistake in it spreads |
| Search for the new question together with the last one | No extra request | Finds passages about Paris again. The model still has to guess what is meant |
| First let the model write the full question, then search and answer that alone | Search gets a real question; the reader can see how they were understood; answers work as before | A second request for each follow-up |

## Decision

**The model rewrites the follow-up into a full question.** It gets the last three questions with their answers. Search and the answer then work as if somebody had typed the full question. The model that answers **never sees the conversation**, so nothing said earlier can count as proof.

**The reader sees the full question**, as "Understood as: How much can I spend on a hotel in Lisbon?". A wrong guess is then easy to notice. If the model's reply cannot be used, the question is taken as it was typed.

**The caller sends the conversation** in `earlier`, and DocuMind stores nothing. On the website it lives in the open page. Loading the page again or choosing "New conversation" forgets it.

**Only follow-ups cost a second request.** A first question is never rewritten. Follow-ups count twice towards the two limits that protect the free allowance of a hosted model, `DEMO_ANSWERS_PER_DAY` and `ANSWERS_PER_DAY_ON_SITE`. For the organisation, and per minute, one question stays one answer.

## How well it works

`manage.py evaluate_answers` asks Qwen3.5 4B 15 questions that follow others, about the made-up company:

| | Result |
| --- | --- |
| 11 with an answer in the documents | 10 right |
| 4 without | 4 refused |

- **The one that is not right** was understood well, as "Can new baristas work from home?". The answer then says that only office staff may, and not simply no.
- **A complete question sometimes gets a detail from before.** After a question about holiday, "Was ist die Kündigungsfrist?" (What is the notice period?) became "What is the notice period for the holiday?". The English one had the same problem in a first run. A sentence in the instructions fixed that, but not the German one, which is not among the 15.
- Claude, an AI model, wrote the questions, and no person has checked them. After the first run the instructions were changed once, and one pattern now also accepts "March 31" for "31 March", so fresh questions may score lower.
- **This was not measured with gpt-oss-120b**, the model of the public demo.

## Consequences

- An answer to a follow-up takes a few seconds longer: about 4 on 4 CPU cores.
- Every question after the first in a conversation costs the second request, also one about something new, because only the model can tell. "New conversation" avoids it.
- In the public demo, a day has room for 60 first questions or 30 follow-ups, or a mix.
- An instruction hidden in a document could get into an answer, and from there into the next full question. It can spoil that question, which the reader sees, but the answer still needs a quote that is in the documents.
- The model remembers three questions. "The first one you mentioned" does not work after that.
- The website shows the passages for a follow-up only with the answer, because before that only the API knows the full question.
- With a hosted model, up to three earlier questions and answers are sent along with a follow-up. The privacy page says so.

## Revisit when

People want to come back to old conversations. Storing them needs rules for who can read them and when they are deleted.
