# ADR 0015: Reset a forgotten password with a link by email

- Status: Accepted
- Date: 2026-12-29

## Context

Somebody who forgot their password could not get back in without the person who runs DocuMind. A way around the password is also a way in for others, so it must not be weaker than the password. It has to work today on one person's computer, without a paid service, and later on the internet with real email.

## Options

| Option | For | Against |
| --- | --- | --- |
| A link by email | Familiar; proves that the person can read that inbox | Needs a mail server |
| Recovery codes shown once | No email | People lose them, and accounts that already exist have none |
| Only a command on the server | Nothing new to attack | Only the person who runs DocuMind can do it |

## Decision

**A link by email**, made with Django's own token. It works once and for one hour. The token depends on the current password and the last sign-in, so using the link, changing the password or signing in makes it invalid. Nothing is stored in the database.

Nobody learns **who has an account**. The API gives the same answer for every email, and the worker looks the account up afterwards, so the time it takes says nothing either.

The **link starts with `SITE_URL`** from the settings. Taking the address from the request would let an attacker send people a real email with a link to the attacker's site. The token comes after the `#`, which browsers do not send to servers, so it does not end up in logs.

A new password **signs the account out everywhere**, in case somebody else was using it. API keys keep working, because they belong to the organisation ([ADR 0011](0011-api-keys-and-usage-limits.md)).

On a developer's computer, Docker Compose runs **Mailpit**, a small inbox that catches every email and sends nothing on. As soon as `EMAIL_HOST` is set, emails go to that SMTP server and the site stops mentioning the test inbox. Any provider with SMTP works, including free ones.

## Consequences

- Five emails per hour can be sent to one address, so nobody can flood another person's inbox. Somebody could use this up on purpose and delay a real reset.
- Anyone who uses the computer that runs the test inbox can read the links in it. It listens on that computer only, and must not run on a public server.
- If the mail server is down, the worker tries three more times and then gives up. The person sees nothing of this and has to ask again.
- `manage.py changepassword` still works when there is no email at all.

## Revisit when

People can sign up by themselves (confirm their email with the same kind of link), or a second factor is added.
