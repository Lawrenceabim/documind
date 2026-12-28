import { expect, test } from "vitest";
import { ApiError, messageFrom, unwrap } from "./client";

const response = (status: number, headers = {}) => new Response(null, { status, headers });

test("messageFrom reads both shapes of error that the API uses", () => {
  expect(messageFrom({ detail: "Not found." }, response(404))).toBe("Not found.");
  expect(messageFrom({ detail: ["Wrong."] }, response(400))).toBe("Wrong.");
  expect(messageFrom({ file: ["Too large."], name: ["Taken."] }, response(400))).toBe(
    "Too large. Taken.",
  );
  // A 409 also has the id of a document, which is not for people.
  expect(messageFrom({ detail: "Taken.", document_id: "d1" }, response(409))).toBe("Taken.");
});

test("messageFrom has an answer for a page that is not JSON", () => {
  expect(messageFrom("<html>502 Bad Gateway</html>", response(502))).toBe(
    "DocuMind had a problem. Try again in a moment.",
  );
});

test("messageFrom says how long to wait", () => {
  expect(messageFrom({ detail: "Throttled." }, response(429, { "Retry-After": "42" }))).toContain(
    "42 seconds",
  );
});

test("unwrap throws an ApiError when the API is down or says no", async () => {
  await expect(unwrap(Promise.reject(new TypeError("Failed to fetch")))).rejects.toMatchObject({
    status: 0,
  });
  const refused = unwrap(Promise.resolve({ error: { detail: "No." }, response: response(403) }));
  await expect(refused).rejects.toEqual(new ApiError("No.", 403, { detail: "No." }));
});
