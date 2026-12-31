# API keys and usage limits

An API key lets a script or another app use DocuMind without a person signing in. [ADR 0011](adr/0011-api-keys-and-usage-limits.md) explains the design.

## Create a key

Only owners can do this. Sign in at http://localhost:3000/, open **API keys and usage**, and choose a name and what the key may do.

With the API it is `POST /organisations/{org_id}/api-keys/`:

```json
{ "name": "My script", "access": "read" }
```

| Field | Meaning |
| --- | --- |
| `access` | `read` can list, search and ask questions. `write` can also create knowledge bases, and upload, update and delete documents. Only a signed-in person can rename or delete a knowledge base. |
| `knowledge_base` | Optional. The id of the only knowledge base the key may use. The key is deleted together with it. |

Copy the key. It is shown only once. If you lose it, revoke it and create another.

No key can list members or manage keys, whatever its access.

## Use it

In PowerShell:

```powershell
$key = "documind_..."
$org = "your org_id"
$kb = "your kb_id"
$base = "http://localhost:8000/api/v1/organisations/$org/knowledge-bases/$kb"

# Search
$found = Invoke-RestMethod "$base/search/?q=refund" -Headers @{ Authorization = "Bearer $key" }
$found.results | Select-Object document_name, text

# Ask
$body = @{ question = "How do I get a refund?" } | ConvertTo-Json
Invoke-RestMethod "$base/answers/" -Method Post -Body $body -ContentType "application/json" -Headers @{ Authorization = "Bearer $key" } | ConvertTo-Json -Depth 5

# Ask in one language and get the answer in another ("language" is optional)
$body = @{ question = "How do I get a refund?"; language = "pt" } | ConvertTo-Json

# Ask a follow-up. DocuMind remembers nothing, so send up to three earlier questions, oldest first
$first = Invoke-RestMethod "$base/answers/" -Method Post -Body (@{ question = "How long do refunds take?" } | ConvertTo-Json) -ContentType "application/json" -Headers @{ Authorization = "Bearer $key" }
$body = @{ question = "And for damaged goods?"; earlier = @(@{ question = $first.question; answer = $first.answer }) } | ConvertTo-Json -Depth 5

# Upload (needs a write key)
curl.exe -H "Authorization: Bearer $key" -F "file=@backend/tests/data/travel-policy.pdf" "$base/documents/"
```

In the docs page, click **Authorize** and paste the key. While it is set, it is used instead of your sign-in, so remember to log out of it there.

## Revoke a key

Choose **Revoke** next to it on the website, or send `DELETE /organisations/{org_id}/api-keys/{key_id}/`. It stops working at once and stays in the list with a `revoked_at` date. `last_used_at` helps to find keys nobody uses.

## Limits

| Setting in `.env` | Default | Counted per |
| --- | --- | --- |
| `REQUESTS_PER_MINUTE` | 120 | API key or person |
| `REQUESTS_PER_MINUTE_PER_ADDRESS` | 600 | IP address |
| `UPLOADS_PER_DAY` | 200 | Organisation |
| `ANSWERS_PER_MINUTE` | 10 | API key or person |
| `ANSWERS_PER_DAY` | 200 | Organisation |
| `NEW_ORGANISATIONS_PER_DAY` | 10 | Person |

Asking a follow-up takes two requests to the language model. It still counts as one answer here, but as two towards the limits of a public site, `DEMO_ANSWERS_PER_DAY` and `ANSWERS_PER_DAY_ON_SITE` ([ADR 0020](adr/0020-follow-up-questions.md)).

Days start at midnight UTC. A limit of 0 switches that use off. After editing `.env`, run `docker compose up -d`.

Over a limit, the API answers `429` with a `detail` message and a `Retry-After` header in seconds. `GET /organisations/{org_id}/usage/` shows what an organisation has used today.

| Status | Meaning |
| --- | --- |
| 401 | The key is wrong or revoked. |
| 403 | The key is valid but may not do this. |
| 404 | The address is outside what the key can see, or does not exist. |
| 429 | A limit was reached. |
| 503 | Redis is down, so uploads and answers are refused until limits can be counted. Or, for answers, the language model is not ready. |
