import { describe, expect, test } from "vitest";
import type { Passage } from "../api/queries";
import {
  formatTime,
  markQuote,
  markWords,
  matchOf,
  placeOf,
  questionAbout,
  snippetOf,
  splitCitations,
} from "./text";

const marked = (pieces: { text: string; marked: boolean }[]) =>
  pieces.filter((piece) => piece.marked).map((piece) => piece.text);
const joined = (pieces: { text: string }[]) => pieces.map((piece) => piece.text).join("");

describe("markQuote", () => {
  test("marks the quote and keeps the rest", () => {
    const pieces = markQuote("Everyone gets 28 days. Ask HR.", "28 days");
    expect(marked(pieces)).toEqual(["28 days"]);
    expect(joined(pieces)).toBe("Everyone gets 28 days. Ask HR.");
  });

  test("shows the passage unmarked when the quote is not in it", () => {
    expect(markQuote("Text", "other")).toEqual([{ text: "Text", marked: false }]);
    expect(markQuote("Text", "")).toEqual([{ text: "Text", marked: false }]);
  });
});

describe("markWords", () => {
  test("marks whole words in any case, but not common ones", () => {
    const text = "The hotel limit in Paris. Hotels differ.";
    const pieces = markWords(text, "What is the HOTEL limit in paris?");
    expect(marked(pieces)).toEqual(["hotel", "limit", "Paris"]);
    expect(joined(pieces)).toBe(text);
  });

  test("treats the characters of a search as text, not as a pattern", () => {
    expect(marked(markWords("abc a.c (", "a.c ( .* [x"))).toEqual([]);
    expect(marked(markWords("café Straße", "CAFÉ straße"))).toEqual(["café", "Straße"]);
  });
});

test("splitCitations only turns numbers with a source into links", () => {
  expect(splitCitations("28 days. [1] See [7] and [x].", [1])).toEqual([
    { text: "28 days. " },
    { citation: 1 },
    { text: " See " },
    { text: "[7]" },
    { text: " and [x]." },
  ]);
});

test("placeOf names the pages and the section when the file has them", () => {
  const at = (page_start: number | null, page_end: number | null, section_path: string[]) =>
    placeOf({ page_start, page_end, section_path } as Passage);
  expect(at(2, 2, ["Hotels", "City limits"])).toBe("Page 2, Hotels › City limits");
  expect(at(2, 3, [])).toBe("Pages 2 to 3");
  expect(at(null, null, ["Prices"])).toBe("Prices");
  expect(at(null, null, [])).toBe("");
});

describe("snippetOf", () => {
  const passage = (text: string) => ({ text, section_path: ["Hotels"] }) as Passage;

  test("leaves out the heading and marks the words", () => {
    const pieces = snippetOf(passage("## Hotels\n\nThe limit is 140 euros."), "limit");
    expect(joined(pieces)).toBe("The limit is 140 euros.");
    expect(marked(pieces)).toEqual(["limit"]);
  });

  test("starts close to a match that is far into the passage", () => {
    const pieces = snippetOf(passage(`${"Something else. ".repeat(30)}The limit is 140.`), "limit");
    expect(joined(pieces)).toMatch(/^… /);
    expect(joined(pieces).length).toBeLessThan(100);
  });

  test("keeps a passage without a match, or with only a heading", () => {
    expect(joined(snippetOf(passage("Long. ".repeat(50)), "x"))).toHaveLength(299);
    expect(joined(snippetOf(passage("Hotels"), "x"))).toBe("Hotels");
  });
});

test("matchOf names only the searches that found the passage", () => {
  expect(matchOf({ semantic_rank: 1, keyword_rank: 3 } as Passage)).toBe("meaning #1, words #3");
  expect(matchOf({ semantic_rank: null, keyword_rank: 2 } as Passage)).toBe("words #2");
  expect(matchOf({ semantic_rank: null, keyword_rank: null } as Passage)).toBe("");
});

test("questionAbout keeps a heading that is a question", () => {
  expect(questionAbout("Can I change my order?")).toBe("Can I change my order?");
  expect(questionAbout("Hotels")).toBe("What do these documents say about Hotels?");
});

test("formatTime adds the date only when it was another day", () => {
  const now = new Date(2026, 11, 29, 12, 0);
  const today = formatTime(new Date(2026, 11, 29, 9, 5).getTime(), now);
  expect(today).toMatch(/9:05/);
  expect(today).not.toMatch(/29/);
  expect(formatTime(new Date(2026, 11, 28, 23, 59).getTime(), now)).toMatch(/28/);
});
