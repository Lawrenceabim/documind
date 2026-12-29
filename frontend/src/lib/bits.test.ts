import { expect, test } from "vitest";
import { asciiBits, drawWithBits, toLetters } from "./bits";

test("toLetters keeps what can be drawn, and whole words", () => {
  expect(toLetters("Größe der Straße, Café-Menü?")).toBe("GROSSE DER STRASSE CAFE-MENU");
  expect(toLetters("one two three", 9)).toBe("ONE TWO");
  expect(toLetters("extraordinarily", 5)).toBe("EXTRA");
  expect(toLetters("你好 – ?")).toBe("");
});

test("the bits are the ASCII code of the text", () => {
  expect(asciiBits("A1")).toBe("0100000100110001");
  const { bits } = drawWithBits(["A1"]);
  expect(bits.map((bit) => bit.value).join("")).toMatch(/^0100000100110001/);
});

test("every letter can be drawn, inside the given size", () => {
  const all = "ABCDEFGHIJKLMNOPQRSTUVWXYZ-0123456789";
  for (const letter of toLetters(all, all.length)) {
    const { bits, columns, rows } = drawWithBits([letter]);
    expect(bits.length, letter).toBeGreaterThan(0);
    expect(Math.max(...bits.map((bit) => bit.column))).toBeLessThan(columns);
    expect(Math.max(...bits.map((bit) => bit.row))).toBeLessThan(rows);
  }
});
