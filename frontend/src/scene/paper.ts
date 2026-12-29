/** Draws passages as sheets of paper, and knows where on the sheet each word ended up. */

export type Sheet = {
  /** Sheets with the same key look the same. */
  key: string;
  name: string;
  place: string;
  text: string;
  headings: string[];
};

/** A part of a sheet, from 0 to 1, measured from the top left. */
export type Box = { x: number; y: number; width: number; height: number };

export type Line = { text: string; start: number; heading: boolean };

export const WIDTH = 1024;
export const HEIGHT = 1448; // the shape of A4
const MARGIN = 100;
const TOP = 196;
const BOTTOM = HEIGHT - 90;
const FONT = '"Saira Variable", sans-serif';
const INK = "#161214";
const SOFT = "#857c7e";

type Measure = (text: string, heading: boolean) => number;

/** Splits a text into lines that fit, and remembers where each line starts in the text. */
export function layOut(text: string, headings: string[], width: number, measure: Measure): Line[] {
  const lines: Line[] = [];
  let offset = 0;
  for (const paragraph of text.split("\n")) {
    const plain = paragraph.replace(/^#+\s*/, "");
    const heading = plain !== paragraph || headings.includes(plain.trim());
    let start = offset + paragraph.length - plain.length;
    let line = "";
    for (const word of plain.split(" ")) {
      const longer = line ? `${line} ${word}` : word;
      if (line && measure(longer, heading) > width) {
        lines.push({ text: line, start, heading });
        start += line.length + 1;
        line = word;
      } else line = longer;
    }
    lines.push({ text: line, start, heading });
    offset += paragraph.length + 1;
  }
  return lines;
}

/** Draws the sheet and says where the quote is on it. A quote far down is moved into view. */
export function drawSheet(canvas: HTMLCanvasElement, sheet: Sheet, quote = ""): Box[] {
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const pen = canvas.getContext("2d");
  if (!pen) return [];
  const inside = WIDTH - 2 * MARGIN;
  let size = 1;
  let lines: Line[] = [];
  const setFont = (heading: boolean) => {
    pen.font = heading ? `650 ${42 * size}px ${FONT}` : `430 ${31 * size}px ${FONT}`;
  };
  const height = (line: Line) => (line.text === "" ? 20 : line.heading ? 60 : 47) * size;
  // Short passages get large letters, so that they fill the sheet.
  for (size of [1.8, 1.6, 1.4, 1.2, 1]) {
    lines = layOut(sheet.text, sheet.headings, inside, (text, heading) => {
      setFont(heading);
      return pen.measureText(text).width;
    });
    if (lines.reduce((sum, line) => sum + height(line), TOP) <= BOTTOM) break;
  }

  pen.fillStyle = "#f6f2ee";
  pen.fillRect(0, 0, WIDTH, HEIGHT);
  pen.fillStyle = SOFT;
  pen.font = `500 23px ${FONT}`;
  pen.fillText(fit(pen, sheet.name, inside * 0.6), MARGIN, 92);
  pen.textAlign = "right";
  pen.fillText(fit(pen, sheet.place, inside * 0.36), WIDTH - MARGIN, 92);
  pen.textAlign = "left";
  pen.fillRect(MARGIN, 112, inside, 2);

  const from = quote ? sheet.text.indexOf(quote) : -1;
  const to = from + quote.length;
  // Start further down when the end of the quote would be below the sheet.
  let first = 0;
  if (from >= 0) {
    const last = lines.findLastIndex((line) => line.start < to);
    let used = 0;
    for (let index = last; index >= 0; index--) {
      used += height(lines[index] as Line);
      if (TOP + used > BOTTOM) break;
      first = index;
    }
  }

  const boxes: Box[] = [];
  let y = TOP + 31 * (size - 1);
  pen.fillStyle = INK;
  for (const line of lines.slice(first)) {
    if (y > BOTTOM) break;
    setFont(line.heading);
    pen.fillText(line.text, MARGIN, y);
    const start = Math.max(from, line.start) - line.start;
    const end = Math.min(to, line.start + line.text.length) - line.start;
    if (from >= 0 && end > start) {
      const left = pen.measureText(line.text.slice(0, start)).width;
      const right = pen.measureText(line.text.slice(0, end)).width;
      boxes.push({
        x: (MARGIN + left - 5) / WIDTH,
        y: (y - 33 * size) / HEIGHT,
        width: (right - left + 10) / WIDTH,
        height: (44 * size) / HEIGHT,
      });
    }
    y += height(line);
  }
  return boxes;
}

const CARD = 1100;
const MOST_LINES = 4;

/** The quote on a card of its own, as large as its length allows. */
export function drawQuote(canvas: HTMLCanvasElement, quote: string) {
  const pen = canvas.getContext("2d");
  if (!pen) return;
  const text = quote.replace(/\s+/g, " ");
  const inside = CARD - 130;
  let size = 0;
  let lines: Line[] = [];
  for (size of [66, 54, 44, 38]) {
    pen.font = `580 ${size}px ${FONT}`;
    const measure = (part: string) => pen.measureText(part).width;
    // Lines of about the same length, so that no word is alone on the last one.
    const all = measure(text);
    const even = Math.min(inside, (all / Math.ceil(all / inside)) * 1.12);
    lines = layOut(text, [], even, measure);
    if (lines.length <= MOST_LINES) break;
  }
  const isCut = lines.length > MOST_LINES;
  lines = lines.slice(0, MOST_LINES);
  const step = size * 1.42;
  canvas.width = CARD;
  canvas.height = Math.round(lines.length * step + size * 0.9);
  pen.font = `580 ${size}px ${FONT}`;
  pen.fillStyle = "#fbf9f6";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  lines.forEach((line, index) => {
    const shown = isCut && index === MOST_LINES - 1 ? `${line.text} …` : line.text;
    const y = size * 0.45 + index * step;
    pen.fillStyle = "#ffb4b9";
    pen.fillRect(50, y + size * 0.08, pen.measureText(shown).width + 28, step * 0.88);
    pen.fillStyle = "#140a0c";
    pen.fillText(shown, 64, y + size * 1.02);
  });
}

function fit(pen: CanvasRenderingContext2D, text: string, width: number): string {
  if (pen.measureText(text).width <= width) return text;
  let end = text.length;
  while (end > 1 && pen.measureText(`${text.slice(0, end)}…`).width > width) end--;
  return `${text.slice(0, end)}…`;
}
