# ADR 0017: The demo runs on Vercel, from the same Docker image

- Status: Accepted
- Date: 2026-12-29

## Context

The demo ([ADR 0016](0016-public-demo.md)) should be online for anybody, and cost nothing. DocuMind needs about 0.5 GB of memory for its embedding model, and the local language model needs 4 GB more, which no free host offers.

## Options

| Option | For | Against |
| --- | --- | --- |
| Vercel | 2 GB of memory and a full processor; no credit card; website and API on one address | Two of the parts it needs (services and containers) are still in beta; only for non-commercial use |
| Render | Simple, and runs containers | 512 MB and a tenth of a processor: loading the embedding model took 48 seconds in a test with these limits, and about 2 seconds for each question |
| Google Cloud Run | Fits well | Needs a credit card, and charges for use beyond the free part |
| Hugging Face Spaces | Made for models | Docker needs a paid plan |

## Decision

**Vercel** runs two services from this repository. The API is the **same Docker image** as on a developer's computer, so what CI tests is what goes online, and the image already contains the embedding model. The website is built by Vercel, and `vercel.json` gives it the same security headers as nginx.

The database is at **Neon**, the counters for the usage limits are at **Upstash**, and **gpt-oss-120b at Groq** writes the answers. Groq says that it does not train on what it gets.

**Vercel never gets the password of the database's owner.** `python -m config.online` runs on a developer's computer. It creates the tables and loads the documents, and gives Vercel only the restricted role, to which row-level security applies. The alternative was to do this while Vercel builds, but then the owner's password would also be readable by the running server.

**Every connection checks the certificate** of the other server, also those to Neon and Upstash. Encryption alone would not notice somebody who poses as one of them.

**Only `main` goes online.** Otherwise each branch would get its own copy with access to the same database.

The first model was the smaller gpt-oss-20b, which has the same free limits. It quoted correctly but misread some passages. It said that an AI system may give people a social score, and that directors are not liable. gpt-oss-120b got both right and also answers in one to two seconds. This was a check of a few questions and not a measurement.

gpt-oss-20b also answered 4 of 12 English questions in German, although DocuMind asks for the language of the question. When it was told "English", it answered in English. `LLM_NAME_QUESTION_LANGUAGE` therefore names the question's language, if that is certain. It is off for the local model, whose scores were measured without it.

## Consequences

- After a quiet time the first visitor waits while the server starts. The embedding model loads in the background meanwhile.
- A change of the tables needs the command again, or the new version cannot run.
- If the free allowance is used up, the demo pauses until the next month, and there is no bill.
- There is no worker and no email server online. Nobody can upload there, and the site says that it cannot send emails.

## Revisit when

The demo gets more visitors than the free plans allow, or people should be able to sign up.
