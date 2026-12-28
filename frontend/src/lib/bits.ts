/** The date and time, drawn with the 0s and 1s of their own ASCII codes. */

/** Letters of 5 by 7 dots, one string per row. Only what dates and times in English need. */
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
  L: "#.... #.... #.... #.... #.... #.... #####",
  M: "#...# ##.## #.#.# #.#.# #...# #...# #...#",
  N: "#...# ##..# #.#.# #..## #...# #...# #...#",
  O: ".###. #...# #...# #...# #...# #...# .###.",
  P: "####. #...# #...# ####. #.... #.... #....",
  R: "####. #...# #...# ####. #.#.. #..#. #...#",
  S: ".#### #.... #.... .###. ....# ....# ####.",
  T: "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
  U: "#...# #...# #...# #...# #...# #...# .###.",
  V: "#...# #...# #...# #...# #...# .#.#. ..#..",
  W: "#...# #...# #...# #.#.# #.#.# ##.## #...#",
  Y: "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..",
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
  ":": "..... ..#.. ..#.. ..... ..#.. ..#.. .....",
};

const WIDTH = 6; // 5 dots and a gap
const HEIGHT = 9; // 7 dots and the space between two lines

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

const DAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
const MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(" ");
const two = (value: number) => String(value).padStart(2, "0");

/** Such as "MON 28 DEC" and "2026 16:05". */
export function dateLines(now: Date): [string, string] {
  return [
    `${DAYS[now.getDay()]} ${two(now.getDate())} ${MONTHS[now.getMonth()]}`,
    `${now.getFullYear()} ${two(now.getHours())}:${two(now.getMinutes())}`,
  ];
}
