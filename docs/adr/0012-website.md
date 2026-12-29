# ADR 0012: A React site on the same address as the API, signed in with a session cookie

- Status: Accepted
- Date: 2026-12-28

## Context

People need to sign in, upload, search and ask without the API docs page. The API is for other programs too, so the site must not get private shortcuts into it. It shows text from documents and from a language model, and neither can be trusted: a document can contain HTML that is meant to run in the reader's browser.

## Options for the site

| Option | For | Against |
| --- | --- | --- |
| React + TypeScript + Vite | Uses the same public API as everyone else; types can be generated from the API schema; existing skill | A second toolchain (Node) |
| Django templates with HTMX | One language, no build step | Goes around the API, so the API would be less tested |
| Next.js | Server rendering | Another server to run, for pages that nobody can see without signing in |

## Options for staying signed in

| Option | For | Against |
| --- | --- | --- |
| Django session in an `HttpOnly` cookie | Scripts cannot read it; signing out ends it on the server; built in | Browsers send cookies by themselves, so it needs CSRF protection |
| Token (JWT) in `localStorage` | No CSRF | Any script that runs on the page can steal it; hard to revoke |

## Decision

A **React, TypeScript and Vite** site in `frontend/`. nginx serves the built files and passes `/api/` on to Django, so the browser sees **one address** and no cross-origin (CORS) rules are needed.

Sign-in uses **Django's session cookie**. Django's CSRF check compares a header with a cookie. The site can read that cookie and fill in the header, and another site cannot. DRF skips this check for people who are not signed in, so the login endpoint does it itself.

Document and model text is only ever added to the page as **text**. As a second layer, a **content security policy** lets the browser run only scripts that come from the site itself.

Signed-out visitors see a **landing page**. It shows the real search quality scores, so that endpoint is open to everyone. The scores and questions are in this public repository anyway, and they never include an organisation's data.

The site is dark unless a person chooses light. It is black with one red, so states use brightness and shape, and only a problem has another colour (orange, with a sign).

Three **3D scenes** show how an answer is made. A brain of 0s and 1s stands for the search, a laser reads the pages and lifts out the quote, and a scanner with a lens checks it. On the Ask page the laser shows the real passages and the real quote. The scenes write the words of the question in the 0s and 1s of their own ASCII code. They are made with **three.js**, because WebGL without a library would take far more code. It is about as large as the rest of the site, so a page loads it only when a scene is close to the visible part. The scenes are hidden from screen readers, and everything they say is also text. If the browser has no WebGL, the text is still complete.

A scene draws only while it is visible, less often when nothing happens, and with fewer pixels on a slow computer. While an answer is being written, the laser keeps scanning at 30 frames per second, because a graphics card draws it without taking the processor from the language model. On a computer without a graphics card the scene **holds still** for that time. The other pages have floating 0s and 1s on a plain 2D canvas, with the same rule. All motion stops when the browser asks for reduced motion, or with the **Stop motion** button.

Two screens show how the system works. **Search quality** reads the saved results of the [retrieval evaluation](0009-retrieval-evaluation.md), which are about public documents only, so anybody may see them. **API keys and usage** uses the endpoints from [ADR 0011](0011-api-keys-and-usage-limits.md).

An answer can take a minute. While the model writes, the site runs the same search itself and shows the passages. A small endpoint says whether the model server is ready, so that a person does not wait for a model that is still loading. The page never shows an answer before its quotes are checked, so it shows the steps and their times instead of a half-written answer.

Search results say where each kind of search ranked a passage, such as "meaning #1, words #3". The combined score only makes sense within one search, so it is in the tooltip. Suggested questions come from headings in the documents, not from the model.

API types are generated from the OpenAPI schema. CI makes them again from the current API and type checks the site, so an API change that breaks the site fails the build.

## Consequences

- The site can do nothing that the API does not allow. It hides buttons from viewers for convenience, and the API is what refuses them.
- A wrong password, an unknown email and a disabled account give the same answer. The answer for an unknown email takes about as long, because Django hashes the password anyway.
- One account can be tried 10 times a minute through the API. Somebody could use this to lock a person out for as long as they keep trying. It uses the counters from [ADR 0011](0011-api-keys-and-usage-limits.md). The Django admin login does not have this limit yet.
- There is no sign-up or invitation page. Forgotten passwords are covered by [ADR 0015](0015-forgotten-passwords.md). Accounts are made with `createsuperuser` or in the admin.
- Questions and answers are kept only until the page is closed.
- The search quality screen shows the last results that were saved in the repository. It does not measure again.
- Asking a question on the site searches twice: once for the answer and once for the list of passages. The search takes milliseconds and the answer takes seconds.

## Revisit when

The site is put on the internet, which needs HTTPS and a limit on the admin login. nginx must then be the only way in, with `TRUSTED_PROXIES=1`. Until then, the API sees everyone who uses the site as one address.
