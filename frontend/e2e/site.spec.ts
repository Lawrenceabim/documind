import { expect, type Page, test } from "@playwright/test";

// An existing account, such as one made with `createsuperuser`.
const EMAIL = process.env.SITE_EMAIL ?? "";
const PASSWORD = process.env.SITE_PASSWORD ?? "";
const SAMPLES = "../backend/tests/data";

async function signIn(page: Page, password = PASSWORD) {
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Every run makes its own knowledge base, so runs do not get in each other's way. */
async function createKnowledgeBase(page: Page) {
  const organisationName = page.getByLabel("Organisation name");
  const add = page.getByRole("button", { name: "New knowledge base" });
  await expect(organisationName.or(add)).toBeVisible();
  if (await organisationName.isVisible()) {
    await organisationName.fill("Browser test");
    await page.getByRole("button", { name: "Create" }).click();
  }
  await add.click();
  const name = `Policies ${Date.now()}`;
  const sidebar = page.getByRole("navigation", { name: "Knowledge bases" });
  await sidebar.getByLabel("Knowledge base name").fill(name);
  await sidebar.getByRole("button", { name: "Create" }).click();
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
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(documents).toHaveCount(1);

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  expect(problems).toEqual([]);
});

test("create an API key, use it, and revoke it", async ({ page, playwright, baseURL }) => {
  await page.goto("/");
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
  await page.getByRole("button", { name: "Revoke for good" }).click();
  await expect(page.getByRole("row", { name })).toContainText("Revoked");
  expect((await script.get(list)).ok()).toBe(false);
  await script.dispose();
});

test("show the search quality scores", async ({ page }) => {
  await page.goto("/");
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
  await page.goto("/");
  await signIn(page);
  await createKnowledgeBase(page);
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
  await page.goto("/");
  await signIn(page);
  await createKnowledgeBase(page);
  await page.getByRole("link", { name: "Ask" }).click();
  await page.getByLabel("Ask a question about these documents").fill("How much holiday do I get?");
  await page.keyboard.press("Enter");

  await expect(page.locator(".answer")).toContainText("<b>Enjoy</b>");
  await expect(page.locator("mark")).toHaveText("28 days of paid holiday");
  await expect(page.locator(".sources")).toContainText("Page 3, Holiday");
  await expect(page.locator(".sources img")).toHaveCount(0);
  await page.getByRole("button", { name: "Source 1" }).click();
  await expect(page.locator(".sources > li")).toBeFocused();
});
