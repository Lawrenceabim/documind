# ADR 0011: Hashed, scoped API keys, and usage limits counted in Redis

- Status: Accepted
- Date: 2026-12-28

## Context

Programs need to use the API without a person's password or browser session. Keys leak: they end up in repositories, logs and screenshots. A leaked key should do little damage and be easy to switch off. Separately, one caller in a loop can keep the worker and the model busy for everyone, and answers may later cost money.

## Options for keys

| Option | For | Against |
| --- | --- | --- |
| Random key, looked up by its hash | Revoking works at once; a stolen database contains no usable keys | One database lookup per request |
| Signed token (JWT) | No lookup | Valid until it expires, so revoking needs a list of revoked tokens, which is a lookup again |
| DRF's built-in `TokenAuthentication` | Ready-made | One key per user, stored in plain text, with all of that user's rights |

## Options for counting use

| Option | For | Against |
| --- | --- | --- |
| DRF's built-in throttles | Ready-made | They read a list, change it and write it back, so simultaneous calls can slip past; they trust any `X-Forwarded-For` header by default |
| A counter in Postgres | Durable | Locks a row on every request, and a request that fails rolls its count back |
| A counter in Redis | Atomic, fast, expires by itself; Redis is already running | Counts are lost if Redis loses its data |

## Decision

**Keys** are 256 random bits after the fixed start `documind_`, which helps secret scanners recognise them. Only the SHA-256 hash and the first characters are stored. A slow password hash would add nothing, because random keys cannot be guessed the way passwords can.

A key belongs to one organisation and optionally to one knowledge base. It has `read` or `write` access, with the rights of a viewer or an editor. It never has an owner's rights, so a leaked key cannot create more keys. Views refuse keys unless they opt in, and a key for one knowledge base is refused at every address outside it.

The organisation is unknown until the key has been found, and row-level security shows nothing before then. So the request tells the database the hash it presents, and a policy lets it read that one row and nothing else. The tenant check from [ADR 0004](0004-tenancy-and-row-level-security.md) then applies as for people.

**Limits** use fixed windows: per minute for each address and each caller, per day for each organisation's uploads and answers. They are DRF throttle classes, so a view lists the ones it needs. The address limit runs before the key is checked.

## Consequences

- A request that a short limit refuses is not counted against the daily one. Otherwise a looping script would use up its organisation's day while getting nothing.
- Around the change of a minute, a caller can briefly make twice the allowed calls. The daily limits bound the total.
- When Redis is down, reading still works. Uploads, answers and new organisations are refused, so an outage never means unlimited use.
- New organisations are limited per person, because each one comes with its own daily allowance.
- Addresses are taken from the connection. Behind a reverse proxy, `TRUSTED_PROXIES` must be set, or all callers share one address. Someone with many addresses, which is easy with IPv6, can get around the address limit but not the others.
- The limit to one knowledge base is enforced in the application only. The limit to one organisation is also enforced by the database.
- A key belongs to the organisation, not to its creator. It keeps working when that person leaves, so owners must revoke keys the person knew.
- A failed or invalid question still counts as one of the day's answers.
- Admin sign-in is not covered by these limits.

## Revisit when

A paid model is used (count tokens and money, not questions), keys need expiry dates, or the audit log in Phase 5 should record who created and revoked keys.
