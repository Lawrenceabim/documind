# The public demo

Visitors can look around without an account. They can search and ask, and change nothing ([ADR 0016](adr/0016-public-demo.md)). It is off until you set `DEMO_EMAIL`.

## Try it on your computer

Put this in `.env` and start the stack:

```bash
DEMO_EMAIL=demo@example.com
```

Then load the documents. **Everybody can read what is in these folders**, so only name folders with public files:

```bash
docker compose exec api python manage.py prepare_demo evaluation/corpus
```

Expect one to three minutes for each hundred pages. Run it again after changing the files: it adds new ones, updates changed ones and removes those that are gone.

`POST /api/v1/auth/demo/` now signs a visitor in, and `GET /api/v1/auth/session/` says `"demo_available": true`.

## Settings for a public server

| Setting | Value | Why |
| --- | --- | --- |
| `DJANGO_DEBUG` | `false` | Error pages would show the inside of the program. This also turns the admin site off. |
| `DJANGO_SECRET_KEY` | A long random text | Whoever knows it can sign in as anybody |
| `DJANGO_ALLOWED_HOSTS` | The address of the site | |
| `TRUSTED_PROXIES` | How many proxies the host puts in front | Otherwise all visitors count as one |
| `ANSWERS_PER_DAY` | Less than the hosted model allows | All visitors together |
| `PGSSLMODE` | `require` | Encrypts the connection to a hosted database |

For a hosted language model, set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`. Models that think before they answer also need more room, because their thoughts count as well:

| Setting | Example | |
| --- | --- | --- |
| `LLM_REASONING_EFFORT` | `low` | Leave it out for models without this setting |
| `LLM_MAX_TOKENS` | `3000` | The default of 800 can cut an answer off |

The scores in [ADR 0010](adr/0010-answers-with-checked-citations.md) are for the local model. Run `manage.py evaluate_answers` with a hosted one before you rely on it.
