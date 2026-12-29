import { expect, test } from "vitest";
import { layOut } from "./paper";

test("lines remember where they start in the text", () => {
  const text = "# Hotels\nThe limit is 140 euros a night.\n\nMeals\nUp to 45 euros a day.";
  const lines = layOut(text, ["Meals"], 16, (part) => part.length);
  for (const line of lines) {
    expect(text.slice(line.start, line.start + line.text.length)).toBe(line.text);
    expect(line.text.length).toBeLessThanOrEqual(16);
  }
  expect(lines.filter((line) => line.heading).map((line) => line.text)).toEqual([
    "Hotels",
    "Meals",
  ]);
  expect(lines.map((line) => line.text).join(" ")).toContain("The limit is 140 euros a night.");
});

test("a word that is too long gets a line of its own", () => {
  const lines = layOut("a Reisekostenabrechnung b", [], 10, (part) => part.length);
  expect(lines.map((line) => line.text)).toEqual(["a", "Reisekostenabrechnung", "b"]);
});
