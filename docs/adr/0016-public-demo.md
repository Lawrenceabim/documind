# ADR 0016: Strangers share one account that can only read

- Status: Accepted
- Date: 2026-12-29

## Context

People should be able to try DocuMind from a link, without signing up and without waiting for anyone. They are strangers, so what they can do must be safe to give to anybody. If a hosted language model writes the answers, their questions and the passages go to that company.

## Options

| Option | For | Against |
| --- | --- | --- |
| One shared account that can only read, behind a button | One click; nothing private can get in | Nobody can try it with their own document |
| Sign-up | Everybody has their own space | Needs real email, and rules for deleting people's data; few visitors would bother |
| A new temporary organisation for each visitor, with uploads | Shows everything | Strangers' files on a public server, and passed on to the hosted model |

## Decision

**One shared account.** `DEMO_EMAIL` names it, and without that setting there is no demo. `POST /auth/demo/` signs a visitor in. The account has no password, so there is no other way in, and nobody can reset one.

It is **read-only in two places**. Its role in the demo organisation is viewer. The base class of all views also refuses every change by the demo account, except asking a question. The role alone is not enough: anybody who is signed in may create an organisation, and would then be its owner and could upload.

`manage.py prepare_demo` creates the account, its organisation and the documents from folders of **public files**. It indexes them itself, so a server that only runs the demo needs no worker. Nobody is a member of the demo organisation except the demo account.

The limit of requests and answers per minute counts demo visitors **by address**, because they share an account. The limit of answers per day counts all of them together, which protects the free allowance of a hosted model.

The **admin site is off** unless `DJANGO_DEBUG` or `ADMIN_ENABLED` is on. Its sign-in has no limit on attempts.

A hosted model that is at its limit answers with status 429. DocuMind then says that many people are asking, and not that the model is still being downloaded.

## Consequences

- Visitors cannot see each other's questions, because DocuMind does not store any.
- What visitors type can reach a hosted model. The website has to say so next to the question box before the demo goes online.
- One visitor with many addresses can use up the day's answers. Search still works then.
- Uploading can only be shown in pictures or in a video.

## Revisit when

Visitors should be able to try their own documents.
