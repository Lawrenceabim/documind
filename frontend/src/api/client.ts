import createClient from "openapi-fetch";
import type { paths } from "./schema";

/** A request that the API refused or that never reached it. The message is for people. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly body?: unknown,
  ) {
    super(message);
  }
}

export const api = createClient<paths>({ baseUrl: window.location.origin });

api.use({
  onRequest({ request }) {
    // Django compares this header with its cookie. Another site can make the browser send
    // the cookie, but cannot read it, so it cannot fill in the header.
    if (request.method !== "GET") {
      request.headers.set("X-CSRFToken", readCookie("csrftoken"));
    }
    return request;
  },
});

function readCookie(name: string): string {
  const pair = document.cookie.split("; ").find((cookie) => cookie.startsWith(`${name}=`));
  return pair ? decodeURIComponent(pair.slice(name.length + 1)) : "";
}

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Return the data of a call, or throw an ApiError. */
export async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  let result: Result<T>;
  try {
    result = await call;
  } catch {
    throw new ApiError("DocuMind is not responding. Check that it is still running.", 0);
  }
  if (!result.response.ok) {
    throw new ApiError(
      messageFrom(result.error, result.response),
      result.response.status,
      result.error,
    );
  }
  return result.data as T;
}

/** The API answers {"detail": "..."} or {"field": ["...", "..."]}. */
export function messageFrom(body: unknown, response: Response): string {
  if (response.status === 429) {
    const seconds = Number(response.headers.get("Retry-After"));
    return seconds > 0
      ? `Too many tries. Wait ${seconds} seconds and try again.`
      : "Too many tries. Wait a minute and try again.";
  }
  if (typeof body === "object" && body !== null) {
    const messages = Object.values("detail" in body ? { detail: body.detail } : body)
      .flat()
      .filter((message) => typeof message === "string");
    if (messages.length > 0) return messages.join(" ");
  }
  return response.status >= 500
    ? "DocuMind had a problem. Try again in a moment."
    : "That did not work. Reload the page and try again.";
}
