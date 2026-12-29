/** Short texts, drawn with the 0s and 1s of their own ASCII codes. */

/** Letters of 5 by 7 dots, one string per row. */
const LETTERS: Record<string, string> = {
  A: ".###. #...# #...# ##### #...# #...# #...#",
  B: "####. #...# #...# ####. #...# #...# ####.",
  C: ".###. #...# #.... #.... #.... #...# .###.",
  D: "####. #...# #...# #...# #...# #...# ####.",
  E: "##### #.... #.... ####. #.... #.... #####",
  F: "##### #.... #.... ####. #.... #.... #....",
  G: ".###. #...# #.... #.### #...# #...# .###.",
  H: "#...# #...# #...# ##### #...# #...# #...#",
  I: ".###. ..#.. ..#.. ..#.. ..#.. ..#.. .###.",
  J: "..### ...#. ...#. ...#. ...#. #..#. .##..",
  K: "#...# #..#. #.#.. ##... #.#.. #..#. #...#",
  L: "#.... #.... #.... #.... #.... #.... #####",
  M: "#...# ##.## #.#.# #.#.# #...# #...# #...#",
  N: "#...# ##..# #.#.# #..## #...# #...# #...#",
  O: ".###. #...# #...# #...# #...# #...# .###.",
  P: "####. #...# #...# ####. #.... #.... #....",
  Q: ".###. #...# #...# #...# #.#.# #..#. .##.#",
  R: "####. #...# #...# ####. #.#.. #..#. #...#",
  S: ".#### #.... #.... .###. ....# ....# ####.",
  T: "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
  U: "#...# #...# #...# #...# #...# #...# .###.",
  V: "#...# #...# #...# #...# #...# .#.#. ..#..",
  W: "#...# #...# #...# #.#.# #.#.# ##.## #...#",
  X: "#...# #...# .#.#. ..#.. .#.#. #...# #...#",
  Y: "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..",
  Z: "##### ....# ...#. ..#.. .#... #.... #####",
  "0": ".###. #...# #..## #.#.# ##..# #...# .###.",
  "1": "..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.",
  "2": ".###. #...# ....# ..##. .#... #.... #####",
  "3": ".###. #...# ....# ..##. ....# #...# .###.",
  "4": "...#. ..##. .#.#. #..#. ##### ...#. ...#.",
  "5": "##### #.... ####. ....# ....# #...# .###.",
  "6": ".###. #.... #.... ####. #...# #...# .###.",
  "7": "##### ....# ...#. ..#.. .#... .#... .#...",
  "8": ".###. #...# #...# .###. #...# #...# .###.",
  "9": ".###. #...# #...# .#### ....# ....# .###.",
  "-": "..... ..... ..... .###. ..... ..... .....",
};

const WIDTH = 6; // 5 dots and a gap
const HEIGHT = 9; // 7 dots and the space between two lines

/** The longest line that `toLetters` gives, and the most dots it can have. */
export const MOST_LETTERS = 28;
export const MOST_BITS = MOST_LETTERS * 35;

export type Bit = { column: number; row: number; value: "0" | "1" };

/** The text as ASCII codes of 8 bits: "A" is 01000001. */
export function asciiBits(text: string): string {
  return [...text].map((letter) => letter.charCodeAt(0).toString(2).padStart(8, "0")).join("");
}

/** Where to put each bit so that together they draw the lines. */
export function drawWithBits(lines: string[]): { bits: Bit[]; columns: number; rows: number } {
  const code = asciiBits(lines.join(" "));
  const bits: Bit[] = [];
  lines.forEach((line, lineIndex) => {
    [...line].forEach((letter, letterIndex) => {
      (LETTERS[letter] ?? "").split(" ").forEach((dots, y) => {
        [...dots].forEach((dot, x) => {
          if (dot !== "#") return;
          bits.push({
            column: letterIndex * WIDTH + x,
            row: lineIndex * HEIGHT + y,
            // More dots than code, so the code starts again when it runs out.
            value: code[bits.length % code.length] === "1" ? "1" : "0",
          });
        });
      });
    });
  });
  const longest = Math.max(0, ...lines.map((line) => line.length));
  return { bits, columns: longest * WIDTH - 1, rows: lines.length * HEIGHT - 2 };
}

/**
 * The text in the letters above, without accents. A text that is too long ends after a
 * whole word. Other alphabets have no letters here, so nothing is left of them.
 */
export function toLetters(text: string, most = MOST_LETTERS): string {
  const words = text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toUpperCase()
    .split(/[^A-Z0-9-]+/)
    .filter((word) => /[A-Z0-9]/.test(word));
  let line = words.shift()?.slice(0, most) ?? "";
  for (const word of words) {
    if (line.length + 1 + word.length > most) break;
    line += ` ${word}`;
  }
  return line;
}
