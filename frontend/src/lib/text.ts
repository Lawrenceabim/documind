import type { Document, Passage } from "../api/queries";

/** A piece of text, and whether to mark it. Pieces are rendered as text, never as HTML. */
export type Piece = { text: string; marked: boolean };

/** Mark the part of a passage that an answer quotes. */
export function markQuote(text: string, quote: string): Piece[] {
  const start = quote ? text.indexOf(quote) : -1;
  if (start < 0) return [{ text, marked: false }];
  const end = start + quote.length;
  return [
    { text: text.slice(0, start), marked: false },
    { text: quote, marked: true },
    { text: text.slice(end), marked: false },
  ].filter((piece) => piece.text !== "");
}

const COMMON_WORDS = new Set(
  (
    "a an and are as at be by can could do does for from had has have how i if in is it its may " +
    "me must my of on or our shall should that the their there they this to was we what when " +
    "where which who why will with would you your"
  ).split(" "),
);

/** Mark the words of a search in a passage, ignoring words like "the". */
export function markWords(text: string, query: string): Piece[] {
  const words = (query.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []).filter(
    (word) => word.length > 1 && !COMMON_WORDS.has(word),
  );
  if (words.length === 0) return [{ text, marked: false }];
  // Only letters and digits are left, so nothing in the query can act as a pattern.
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(${words.join("|")})(?![\\p{L}\\p{N}])`, "giu");
  return text
    .split(pattern)
    .map((piece, index) => ({ text: piece, marked: index % 2 === 1 }))
    .filter((piece) => piece.text !== "");
}

export type AnswerPart = { text: string } | { citation: number };

/** Split an answer at its [1] markers. A number without a source stays plain text. */
export function splitCitations(answer: string, numbers: number[]): AnswerPart[] {
  return answer
    .split(/(\[\d+\])/)
    .filter((part) => part !== "")
    .map((part) => {
      const number = Number(/^\[(\d+)\]$/.exec(part)?.[1]);
      return numbers.includes(number) ? { citation: number } : { text: part };
    });
}

/** Where a passage is in its document, such as "Page 2, Hotels > City limits". */
export function placeOf(passage: Passage): string {
  const { page_start: first, page_end: last, section_path: sections } = passage;
  const pages = first && (last && last !== first ? `Pages ${first} to ${last}` : `Page ${first}`);
  return [pages, sections.join(" › ")].filter(Boolean).join(", ");
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function statusOf(document: Document): { label: string; tone: "ok" | "wait" | "bad" } {
  if (document.status === "failed") {
    return {
      label: document.searchable_version ? "Update failed" : "Failed",
      tone: "bad",
    };
  }
  if (document.status === "pending") {
    return { label: document.searchable_version ? "Updating" : "Indexing", tone: "wait" };
  }
  return { label: "Ready", tone: "ok" };
}

export function formatScore(score: number): string {
  return score.toFixed(score < 0.1 ? 4 : 3);
}

export function formatDate(value: string): string {
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
