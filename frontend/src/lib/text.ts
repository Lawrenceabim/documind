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
    "many me much must my of on or our shall should that the their there they this to was we what when " +
    "where which who why will with would you your"
  ).split(" "),
);

/** The words of a question that say what it is about, so not words like "the". */
export function searchWords(query: string): string[] {
  return (query.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []).filter(
    (word) => word.length > 1 && !COMMON_WORDS.has(word),
  );
}

/** Mark the words of a search in a passage. */
export function markWords(text: string, query: string): Piece[] {
  const words = searchWords(query);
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

export function countPassages(count: number): string {
  return `${count} ${count === 1 ? "passage" : "passages"}`;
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

/** The page and nearest heading, for lists where the whole path is too long. */
export function shortPlaceOf(passage: Passage): string {
  return placeOf({ ...passage, section_path: passage.section_path.slice(-1) });
}

/** How hybrid search found a passage, such as "meaning #1, words #3". Empty for other searches. */
export function matchOf({ semantic_rank: meaning, keyword_rank: words }: Passage): string {
  return [meaning && `meaning #${meaning}`, words && `words #${words}`].filter(Boolean).join(", ");
}

const LEAD = 60;

/** The part of a passage that says why it was found: no headings, and close to the first match. */
export function snippetOf(passage: Passage, query: string): Piece[] {
  const lines = passage.text.split("\n").map((line) => line.trim());
  // In Markdown files a heading still has its # signs.
  const isHeading = (line = "") =>
    line === "" || passage.section_path.includes(line.replace(/^#+\s*/, ""));
  while (lines.length > 1 && isHeading(lines[0])) lines.shift();
  const text = lines.join(" ");
  const first = markWords(text, query)[0];
  const before = first && !first.marked && first.text.length < text.length ? first.text : "";
  if (before.length <= 2 * LEAD) return markWords(text, query);
  const start = text.indexOf(" ", before.length - LEAD) + 1;
  return markWords(`… ${text.slice(start)}`, query);
}

/** A question about a heading. Some headings already are one. */
export function questionAbout(heading: string): string {
  return heading.endsWith("?") ? heading : `What do these documents say about ${heading}?`;
}

export function formatDuration(milliseconds: number): string {
  if (milliseconds < 1000) return `${Math.round(milliseconds)} ms`;
  return `${(milliseconds / 1000).toFixed(1)} s`;
}

/** The time of day, with the date when that was not today. */
export function formatTime(moment: number, now = new Date()): string {
  const date = new Date(moment);
  const isToday = date.toDateString() === now.toDateString();
  return date.toLocaleString(undefined, {
    ...(!isToday && { day: "numeric", month: "short" }),
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDate(value: string): string {
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
