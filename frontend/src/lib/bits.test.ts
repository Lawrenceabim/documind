import { expect, test } from "vitest";
import { asciiBits, dateLines, drawWithBits } from "./bits";

test("dateLines writes the local date and time", () => {
  expect(dateLines(new Date(2026, 0, 4, 9, 5))).toEqual(["SUN 04 JAN", "2026 09:05"]);
});

test("the bits are the ASCII code of the text", () => {
  expect(asciiBits("A1")).toBe("0100000100110001");
  const { bits } = drawWithBits(["A1"]);
  expect(bits.map((bit) => bit.value).join("")).toMatch(/^0100000100110001/);
});

test("every letter of every date can be drawn, inside the given size", () => {
  for (let day = 0; day < 366; day++) {
    const lines = dateLines(new Date(2028, 0, 1 + day, day % 24, day % 60));
    for (const letter of lines.join("").replaceAll(" ", "")) {
      expect(drawWithBits([letter]).bits.length, letter).toBeGreaterThan(0);
    }
    const { bits, columns, rows } = drawWithBits(lines);
    expect(Math.max(...bits.map((bit) => bit.column))).toBeLessThan(columns);
    expect(Math.max(...bits.map((bit) => bit.row))).toBeLessThan(rows);
  }
});
