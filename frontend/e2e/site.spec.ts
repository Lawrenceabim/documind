import { expect, type Page, test } from "@playwright/test";

// An existing account, such as one made with `createsuperuser`.
const EMAIL = process.env.SITE_EMAIL ?? "";
const PASSWORD = process.env.SITE_PASSWORD ?? "";
const SAMPLES = "../backend/tests/data";

async function signIn(page: Page, password = PASSWORD) {
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Every run makes its own knowledge base, so runs do not get in each other's way. */
async function createKnowledgeBase(page: Page) {
  const organisationName = page.getByLabel("Organisation name");
  const add = page.getByRole("button", { name: "New knowledge base" }).first();
  await expect(organisationName.or(add)).toBeVisible();
  if (await organisationName.isVisible()) {
    await organisationName.fill("Browser test");
    await page.getByRole("button", { name: "Create" }).click();
  }
  await add.click();
  const name = `Policies ${Date.now()}`;
  const dialog = page.getByRole("dialog", { name: "New knowledge base" });
  await dialog.getByLabel("Name").fill(name);
  await dialog.getByLabel("Description").fill("Made by a browser test.");
  await dialog.getByRole("button", { name: "Create and add documents" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Add your first documents")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

test("sign in, upload, replace, search, delete and sign out", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (message) => {
    // Refused requests (a wrong password, a taken name) are part of the test.
    if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) {
      problems.push(message.text());
    }
  });
  page.on("pageerror", (error) => problems.push(error.message));

  await page.goto("/");
  await page.getByRole("link", { name: "Sign in" }).first().click();
  await signIn(page, "wrong password");
  await expect(page.getByRole("alert")).toHaveText("The email or password is not right.");
  await signIn(page);
  await createKnowledgeBase(page);

  const chooser = page.getByLabel("Documents to upload");
  await chooser.setInputFiles([`${SAMPLES}/travel-policy.pdf`, `${SAMPLES}/company-handbook.txt`]);
  const documents = page.locator(".documents > tbody > tr");
  await expect(documents).toHaveCount(2);
  await expect(documents.getByText("Ready", { exact: true })).toHaveCount(2, { timeout: 30_000 });

  // The same name with other contents offers to replace the document.
  await chooser.setInputFiles({
    name: "company-handbook.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Everyone gets 30 days of paid holiday each year."),
  });
  await page.getByRole("button", { name: "Replace it" }).click();
  await expect(documents.filter({ hasText: "v2" })).toContainText("Ready");
  await page.getByRole("button", { name: "Versions of company-handbook.txt" }).click();
  const versions = page.locator(".versions tbody tr");
  await expect(versions).toHaveText([/^v2.*Used by search/, /^v1.*Replaced/]);
  await page.getByRole("button", { name: "Versions of company-handbook.txt" }).click();

  await page.getByRole("link", { name: "Search", exact: true }).click();
  await page
    .getByLabel("Find passages in these documents")
    .fill("How many days of holiday do I get?");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.locator(".results > li").first()).toContainText("30 days of paid holiday");
  await page.getByLabel("Find passages in these documents").fill("hotel limit in Paris");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.locator(".results > li").first()).toContainText("Page 2");
  await page.goBack();
  await expect(page.locator(".results > li").first()).toContainText("30 days of paid holiday");

  await page.getByRole("link", { name: "Ask" }).click();
  await page.getByRole("button", { name: "about Hotels?" }).click();
  await expect(page.getByLabel("Ask a question about these documents")).toHaveValue(
    "What do these documents say about Hotels?",
  );

  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("button", { name: "Delete travel-policy.pdf" }).click();
  await page.getByRole("button", { name: "Delete document" }).click();
  await expect(documents).toHaveCount(1);

  // Signed out, every address leads to the landing page.
  const welcome = page.getByRole("heading", { level: 1, name: /^Answers you can check/ });
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(welcome).toBeVisible();
  await page.goBack();
  await expect(welcome).toBeVisible();
  expect(problems).toEqual([]);
});

test("stay on a new knowledge base when the page before it finishes late", async ({ page }) => {
  const slow = await page.context().newCDPSession(page);
  await slow.send("Emulation.setCPUThrottlingRate", { rate: 6 });
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  const before = new URL(page.url()).pathname.replace(/\/documents$/, "");

  // The list of documents arrives just when the new knowledge base is there.
  let arrive = () => {};
  const late = new Promise<void>((resolve) => {
    arrive = resolve;
  });
  await page.route(`**${before.split("/")[2]}/documents/`, async (route) => {
    const response = await route.fetch();
    await late;
    await route.fulfill({ response });
  });
  await page.route("**/knowledge-bases/", async (route) => {
    const response = await route.fetch();
    if (route.request().method() === "POST") arrive();
    await route.fulfill({ response });
  });
  await page.goto(before);
  await createKnowledgeBase(page);
});

test("meet the landing page first, and return to the address after signing in", async ({
  page,
}) => {
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  const address = page.url();
  await page.getByRole("link", { name: "About DocuMind" }).click();
  const welcome = page.getByRole("heading", { level: 1, name: /^Answers you can check/ });
  await expect(welcome).toBeVisible();
  await page.getByRole("link", { name: "Open DocuMind" }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

  // The logo leads there too, and nobody is signed out by it.
  await page.getByRole("link", { name: "DocuMind", exact: true }).click();
  await expect(welcome).toBeVisible();
  await page.getByRole("link", { name: "Open DocuMind" }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

  await page.context().clearCookies();
  await page.goto(address);
  await expect(welcome).toBeVisible();
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "See how it works" }).click();
  await expect(welcome).toBeVisible();
  await page.getByRole("link", { name: "Sign in" }).click();
  await signIn(page);
  await expect(page).toHaveURL(address);
});

test("offer the demo to people without an account", async ({ page }) => {
  let hasDemo = false;
  await page.route("**/auth/session/", (route) =>
    route.fulfill({ json: { user: null, demo_available: hasDemo } }),
  );
  await page.goto("/login");
  await expect(page.getByText("There is no public sign-up.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Try the demo" })).toHaveCount(0);

  hasDemo = true;
  await page.reload();
  await expect(page.getByRole("button", { name: "Try the demo" })).toBeVisible();
});

test("offer an account where people can sign up", async ({ page }) => {
  const limits = {
    max_upload_bytes: 4 * 1024 * 1024,
    max_passages: 240,
    max_documents: 3,
    account_days: 7,
    can_add_organisations: false,
  };
  const session = { user: null, demo_available: true, sign_up_available: true, limits };
  await page.route("**/auth/session/", (route) =>
    route.fulfill({ json: { ...session, contact_email: "contact@example.com" } }),
  );
  await page.route("**/auth/sign-up/", (route) =>
    route.fulfill({ status: 202, json: { test_inbox: null } }),
  );
  await page.goto("/");
  await page.getByRole("link", { name: "Create a free account" }).click();
  await expect(page).toHaveURL("/sign-up");

  await page.goto("/");
  await page.getByRole("link", { name: "Sign in" }).first().click();
  await page.getByRole("link", { name: "Create one" }).click();
  await expect(page.getByText("deleted after 7 days")).toBeVisible();
  await page.getByLabel("Email").fill("visitor@example.com");
  await page.getByRole("button", { name: "Email me a link" }).click();
  await expect(page.getByRole("status")).toContainText("visitor@example.com");

  await page.goto("/privacy");
  await expect(page.getByRole("link", { name: "contact@example.com" })).toBeVisible();
});

test("pin, rename and delete a knowledge base", async ({ page }) => {
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  const other = page.url();
  await createKnowledgeBase(page);
  await expect(page).not.toHaveURL(other);
  const address = page.url();
  const name = `Renamed ${Date.now()}`;
  const rows = page.getByRole("navigation", { name: "Knowledge bases" }).getByRole("listitem");
  const current = rows.filter({ has: page.locator(".active") });
  const choose = async (choice: string) => {
    await current.getByRole("button", { name: /^Options for/ }).click();
    await page.getByRole("button", { name: choice, exact: true }).click();
  };

  // A pinned one is first, whatever the order was. The browser remembers it.
  await page.goto(other);
  await choose("Pin");
  await expect(rows.first().locator(".active")).toBeVisible();
  await choose("Unpin");
  await page.goto(address);
  await choose("Pin");
  await page.reload();
  await expect(rows.first().locator(".active")).toBeVisible();

  await choose("Rename");
  await page.getByRole("dialog").getByLabel("Name").fill(name);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(page.getByRole("link", { name })).toBeVisible();

  await choose("Delete");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await choose("Delete");
  await page.getByRole("button", { name: "Delete knowledge base" }).click();
  await expect(page.getByRole("link", { name })).toHaveCount(0);
  await expect(page).not.toHaveURL(address);
  await page.goto(address);
  await expect(page.getByText(/this knowledge base/i).first()).toBeVisible();
});

test("show visitors what DocuMind does", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Answers you can check, word for word",
  );
  await page.getByRole("button", { name: "Which antivirus is required?" }).click();
  await expect(page.locator(".example")).toContainText("I don't know");
  // The scores come from the API, which has to allow visitors.
  await expect(page.locator(".intervals > li")).toHaveCount(5);

  // Dark is the default, and the choice stays after loading the page again.
  const html = page.locator("html");
  await expect(html).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Light mode" }).click();
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", "light");
});

test("show everything light in light mode, except the sidebar", async ({ page }) => {
  const [light, dark] = ["rgb(179, 167, 169)", "rgb(26, 18, 20)"];
  await page.goto("/");
  await page.getByRole("button", { name: "Light mode" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveCSS("color", dark);
  await expect(page.locator(".hero")).toHaveCSS("background-color", "rgb(246, 243, 242)");
  await expect(page.locator(".hero .scene.ready canvas")).toBeVisible();
  await expect(page.getByRole("contentinfo")).toContainText("© 2027 · Bimbo Lawrence Damitan");

  await page.goto("/login");
  await signIn(page);
  await expect(page.locator(".shell > aside .copyright a")).toHaveCSS("color", light);
  await expect(page.locator(".shell > main")).toHaveCSS("color", dark);
});

test("create an API key, use it, and revoke it", async ({ page, playwright, baseURL }) => {
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  const orgId = new URL(page.url()).pathname.split("/")[1];
  await page.getByRole("link", { name: "API keys and usage" }).click();
  const name = `Script ${Date.now()}`;
  await page.getByLabel("Name", { exact: true }).fill(name);
  await page.getByRole("button", { name: "Create key" }).click();
  const key = await page.getByLabel("New API key").inputValue();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.locator("body")).not.toContainText(key);

  // A separate client, so that the key is what lets it in, not the browser's sign-in.
  const script = await playwright.request.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${key}` },
  });
  const list = `/api/v1/organisations/${orgId}/knowledge-bases/`;
  expect((await script.get(list)).status()).toBe(200);
  await page.getByRole("button", { name: `Revoke ${name}` }).click();
  await page.getByRole("button", { name: "Revoke key" }).click();
  await expect(page.getByRole("row", { name })).toContainText("Revoked");
  expect((await script.get(list)).ok()).toBe(false);
  await script.dispose();
});

test("show the password, and choose a new one after forgetting it", async ({ page, request }) => {
  await page.goto("/login");
  const password = page.getByLabel("Password", { exact: true });
  await password.fill("can you see me");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(password).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Hide password" }).click();
  await expect(password).toHaveAttribute("type", "password");
  await expect(password).toHaveValue("can you see me");

  // The test inbox of Docker Compose. An older run can have left an email in it.
  const newestLink = async () => {
    const email = await request.get(`http://localhost:8025/view/latest.txt?query=to:${EMAIL}`);
    return (await email.text()).match(/http\S+#\S+/)?.[0];
  };
  const before = await newestLink();
  await page.getByRole("link", { name: "Forgot your password?" }).click();
  // The page before it has a field called Email too.
  await expect(page.getByRole("heading", { name: "Forgot your password?" })).toBeVisible();
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByRole("button", { name: "Send the link" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await expect(page.getByRole("link", { name: "its test inbox" })).toBeVisible();

  let link: string | undefined;
  await expect(async () => {
    link = await newestLink();
    expect(link).toBeDefined();
    expect(link).not.toBe(before);
  }).toPass({ timeout: 15_000 });

  // The same password again, because the other tests need it.
  await page.goto(link ?? "");
  await page.getByLabel("New password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Save the new password" }).click();
  await expect(page.getByText("Your password is changed.")).toBeVisible();
  await signIn(page);
  await createKnowledgeBase(page);

  await page.getByRole("button", { name: "Sign out" }).click();
  await page.goto(link ?? "");
  await page.getByLabel("New password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Save the new password" }).click();
  await expect(page.getByRole("alert")).toContainText("expired or was already used");
});

test("show the search quality scores", async ({ page }) => {
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  await page.getByRole("link", { name: "Search quality" }).click();
  await expect(page.locator(".scores tbody tr").filter({ hasText: "in use" })).toHaveCount(1);
  await page.getByRole("button", { name: "What is EU-CyCLONe?" }).click();
  await expect(page.locator(".versions")).toContainText("Found in");
});

test("say so while the AI model is not ready", async ({ page }) => {
  await page.route("**/language-model/", (route) =>
    route.fulfill({ json: { name: "test", ready: false } }),
  );
  await page.goto("/login");
  await signIn(page);
  await expect(page.locator(".model")).toContainText("Not ready");
});

test("show an answer with its source, and never as HTML", async ({ page }) => {
  // The answer is made up here, so this test does not need the AI model.
  const text = "Holiday\n<img src=x onerror=alert(1)> Everyone gets 28 days of paid holiday.";
  await page.route("**/answers/", (route) =>
    route.fulfill({
      json: {
        answered: true,
        answer: "You get 28 days. [1] <b>Enjoy</b>",
        citations: [
          {
            number: 1,
            quote: "28 days of paid holiday",
            passage: {
              chunk_id: "c",
              document_id: "d",
              document_name: "company-handbook.txt",
              position: 0,
              text,
              section_path: ["Holiday"],
              page_start: 3,
              page_end: 3,
              score: 1,
            },
          },
        ],
        no_answer_reason: null,
        model: "test",
      },
    }),
  );
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  await page
    .getByLabel("Documents to upload")
    .setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("Tea at four.") });
  await page.getByRole("link", { name: "Ask a question about it" }).click();
  await page.getByLabel("Ask a question about these documents").fill("How much holiday do I get?");
  await page.keyboard.press("Enter");

  await expect(page.locator(".asked time")).toHaveText(/\d{1,2}:\d{2}/);
  await expect(page.locator(".answer")).toContainText("<b>Enjoy</b>");
  await expect(page.locator("mark")).toHaveText("28 days of paid holiday");
  await expect(page.locator(".sources")).toContainText("Page 3, Holiday");
  await expect(page.locator(".sources img")).toHaveCount(0);
  await page.getByRole("button", { name: "Source 1" }).click();
  await expect(page.locator(".sources > li")).toBeFocused();
});

test("choose the language of answers, and keep the choice", async ({ page }) => {
  const asked: unknown[] = [];
  await page.route("**/answers/", (route) => {
    asked.push(route.request().postDataJSON());
    return route.fulfill({
      json: {
        answered: false,
        answer: "Das weiß ich nicht.",
        citations: [],
        no_answer_reason: "not_in_passages",
        model: "test",
      },
    });
  });
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  await page
    .getByLabel("Documents to upload")
    .setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("Tea at four.") });
  await page.getByRole("link", { name: "Ask a question about it" }).click();
  const question = page.getByLabel("Ask a question about these documents");
  const language = page.getByLabel("Answer in");

  // The box grows until all of a long question is visible.
  const hidden = () => question.evaluate((box) => box.scrollHeight - box.clientHeight);
  await question.fill("What do these documents say about tea in the afternoon? ".repeat(4));
  expect(await hidden()).toBeLessThanOrEqual(0);

  await expect(language).toHaveValue("");
  await question.fill("When is tea?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.locator(".answer")).toHaveCount(1);

  await language.selectOption({ label: "German" });
  await question.fill("Who makes the tea?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.locator(".answer")).toHaveCount(2);
  await expect(question).toHaveValue("");
  await expect(language).toHaveValue("de");
  await expect(page.locator("[lang=de] .answer")).toHaveCount(1);
  expect(asked).toEqual([
    { question: "When is tea?" },
    {
      question: "Who makes the tea?",
      language: "de",
      earlier: [{ question: "When is tea?", answer: "" }],
    },
  ]);

  await page.reload();
  await expect(language).toHaveValue("de");
});

test("ask follow-up questions, and start a new conversation", async ({ page }) => {
  // Made up here. The first reply is that of an ordinary question.
  const full = "Who makes the tea at four?";
  const asked: { question: string }[] = [];
  await page.route("**/answers/", (route) => {
    const { question } = route.request().postDataJSON();
    asked.push(route.request().postDataJSON());
    const isFollowUp = question === "Who makes it?";
    const passage = {
      chunk_id: "c",
      document_id: "d",
      document_name: "a.txt",
      position: 0,
      text: "Tea at four. Kim makes it.",
      section_path: [],
      page_start: null,
      page_end: null,
      score: 1,
    };
    return route.fulfill({
      json: {
        question: isFollowUp ? full : question,
        answered: true,
        answer: isFollowUp ? "Kim does. [1]" : "At four. [1]",
        citations: [{ number: 1, quote: isFollowUp ? "Kim makes it" : "Tea at four", passage }],
        no_answer_reason: null,
        model: "test",
      },
    });
  });
  await page.goto("/login");
  await signIn(page);
  await createKnowledgeBase(page);
  await page
    .getByLabel("Documents to upload")
    .setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("Tea at four.") });
  await page.getByRole("link", { name: "Ask a question about it" }).click();
  const question = page.getByLabel("Ask a question about these documents");
  const again = page.getByRole("button", { name: "New conversation" });
  await expect(again).toHaveCount(0);

  await question.fill("When is tea?");
  await question.press("Enter");
  await expect(page.locator(".answer")).toHaveText(/At four/);
  await question.fill("Who makes it?");
  await question.press("Enter");

  // Oldest first, and the newest in sight above the question.
  await expect(page.locator(".exchange h2")).toHaveText(["When is tea?", "Who makes it?"]);
  await expect(page.locator(".understood")).toHaveText(`Understood as: ${full}`);
  await expect(page.locator(".answer").last()).toBeInViewport();
  await expect(question).toBeInViewport();
  expect(asked).toEqual([
    { question: "When is tea?" },
    { question: "Who makes it?", earlier: [{ question: "When is tea?", answer: "At four. [1]" }] },
  ]);

  // The sources of an earlier answer are folded until somebody wants to see them.
  const earlier = page.locator(".exchange").first();
  await expect(earlier.locator(".sources mark")).toBeHidden();
  await earlier.getByRole("button", { name: "Source 1" }).click();
  await expect(earlier.locator(".sources mark")).toHaveText("Tea at four");
  await expect(earlier.locator(".sources > li")).toBeFocused();

  await again.click();
  await expect(page.locator(".exchange")).toHaveCount(0);
  await expect(question).toBeFocused();
  await question.fill("Is there coffee?");
  await question.press("Enter");
  await expect(page.locator(".answer")).toHaveCount(1);
  expect(asked.at(-1)).toEqual({ question: "Is there coffee?" });
});
