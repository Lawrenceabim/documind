# ADR 0019: Visitors can sign up for seven days

- Status: Accepted
- Date: 2026-12-30

## Context

The point of DocuMind is asking about your own document, and the public demo ([ADR 0016](0016-public-demo.md)) cannot show that. Strangers' files bring three problems: personal data, abuse, and the free plans of the hosts ([ADR 0017](0017-hosting-the-demo.md)). Vercel gives 4 hours of processor time a month and then pauses the whole site, the demo too. Groq gives 100 answers a day.

## Options

| Option | For | Against |
| --- | --- | --- |
| Sign-up with a confirmed email | Real accounts, and a forgotten password can be reset | Needs an address that sends emails; stores email addresses |
| A temporary space without an account | One click, no email addresses | Lost with the browser, and easy to abuse |
| Only the demo | No risk | Nobody can try their own document |

## Decision

**Sign-up with a confirmed email.** The demo without an account stays.

**Nothing is stored until the link is opened.** The link holds the signed email address and works for one hour. So nobody can block another person's address with an unconfirmed account. Somebody who already has an account gets an email that says so, and the website shows the same text to both.

**Accounts are deleted after seven days**, with everything in them. The date is counted from when the account was made, so this needed no new column. Vercel calls `POST /auth/expired-accounts/` once a day. Anybody may call it, because it only does what is due. People can also delete their account at once.

**The original file is deleted** as soon as its passages are stored.

**A document is read during the upload**, because there is no worker online. With one processor core, 32 pages took 16 seconds to index and 88 pages took 113. The limits follow from that: 4 MB and 240 passages (about 30 pages) for a document, three documents for a person, and ten uploads a day for the whole site. In the worst case that is about three hours a month.

**The demo has answers of its own**: 60 a day, and all accounts together have 30. Neither can use up the other's. The account in `OWNER_EMAIL` has no daily limit and does not count towards the 30, so visitors only notice it once Groq's own limit is reached. The address is a setting of the server, and is safe to trust because an account needs a confirmed email.

**It is off by default**, and stays off without a mail server and a contact address for the privacy page.

## Consequences

- Somebody with ten email addresses can use up the day's uploads. The demo still works.
- Every account has one organisation. With more, the limits would mean nothing.
- If the server stops while it reads a document, that document stays pending. Its owner can delete it.
- Without the files, documents cannot be indexed again after an upgrade. They are gone after a week anyway.
- Passages reach Groq in the USA. The sign-up page, the app and the privacy page say so.
- "Forgot password" waits five seconds online, because without a worker its speed would say who has an account.

## Revisit when

People want to stay longer than a week, or the free plans are too small.
