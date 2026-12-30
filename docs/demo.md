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

## Put it online for free

[Vercel](https://vercel.com) runs DocuMind, [Neon](https://neon.com) has the database, [Upstash](https://upstash.com) counts the questions and [Groq](https://groq.com) writes the answers. None of the four needs a credit card for this ([ADR 0017](adr/0017-hosting-the-demo.md)).

**The keys are passwords.** Never send them to anybody, and never show them in a screenshot.

### 1. Collect three keys

Copy `online/accounts.example.env` to `online/accounts.env` and open the copy in an editor. In PowerShell, in the project's folder:

```powershell
Copy-Item online/accounts.example.env online/accounts.env
notepad online/accounts.env
```

| Line | Where to find it |
| --- | --- |
| `NEON=` | [console.neon.tech](https://console.neon.tech): New Project, region **Europe (Frankfurt)**. Then **Connect**, and copy the text that starts with `postgresql://` |
| `UPSTASH=` | [console.upstash.com](https://console.upstash.com): Redis, Create Database, primary region **Frankfurt (eu-central-1)**, plan **Free**. Then copy the command that starts with `redis-cli` under Details, with the password shown and not as dots |
| `GROQ=` | [console.groq.com/keys](https://console.groq.com/keys): Create API Key |

Paste each one directly after the `=` and save.

### 2. Fill the database

Docker Desktop has to be running, and the computer must not go to sleep. This takes 10 to 45 minutes, mostly for reading the documents. If it stops halfway, run it again: it keeps the documents that are finished.

```powershell
docker compose -f docker-compose.online.yml run --rm --build prepare
```

At the end it writes `online/vercel.env`, which has all settings for Vercel. If a key is wrong, it says which one.

### 3. Create the project at Vercel

1. Open [vercel.com/new](https://vercel.com/new) and import the `documind` repository.
2. Leave the root directory and the build settings as they are, because `vercel.json` has them.
3. Under **Environment Variables**, choose **Import .env** and pick `online/vercel.env`.
4. Click **Deploy**.

From then on, every change on `main` goes online by itself. Other branches do not.

### 4. Let people sign up

This is optional ([ADR 0019](adr/0019-sign-up.md)). Visitors can then upload their own documents for seven days.

1. Create a new Gmail address for the site, because people see it as the sender. Turn on 2-Step Verification for it.
2. Make an app password at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. Fill in the lines for sign-up in `online/accounts.env`, and run step 2 of this page again.
4. Import the new `online/vercel.env` at Vercel, and redeploy.
5. Read `frontend/src/pages/PrivacyPage.tsx`. It names the person and the companies behind the live demo, so change it for a site of your own.

Your own account can ask without a daily limit: set `OWNER_EMAIL` at Vercel to the address you signed up with, and redeploy. Groq's limit still holds for everybody together, so many questions of yours can leave none for visitors that day.

To switch it off, set `SIGN_UP_ENABLED=false` at Vercel and redeploy.

### After a change

Run step 2 again if the public documents or the tables of the database changed. The settings stay the same, so nothing has to be done at Vercel. If you changed a key, replace it at Vercel too, and redeploy.

## Settings on another host

`backend/config/online.py` lists every setting that a public server needs, with the reasons. The scores in [ADR 0010](adr/0010-answers-with-checked-citations.md) are for the local model. Run `manage.py evaluate_answers` with a hosted one before you rely on it.
