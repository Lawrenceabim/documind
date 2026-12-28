import { type RefObject, useEffect, useRef } from "react";
import { dateLines, drawWithBits } from "../lib/bits";
import { useSetting } from "../lib/settings";

const FLOATING = 60;
const FLOATING_ALPHA = 0.2;
const DATE_ALPHA = 0.85;
const MARGIN = 32;
const NARROW = 0.8;
/** Smaller bits are not readable as 0s and 1s. */
const SMALLEST = 5;
/** How far the pointer pushes bits away. */
const REACH = 80;
/** Frames per second: smooth while the date forms, and few while bits only float. */
const BUSY = 40;
const CALM = 15;

type Particle = { x: number; y: number; alpha: number; speed: number; value: "0" | "1" };
type DateBit = Particle & { toX: number; toY: number };

type Props = {
  /** The date is only written where it fits under this element. */
  under: RefObject<HTMLElement | null>;
  /** Hold still, so that the processor is free for something else. */
  paused?: boolean;
};

/** Floating 0s and 1s behind the page. In free space they gather and write the date and time. */
export function Bits({ under, paused = false }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [motion] = useSetting("motion");
  const [theme] = useSetting("theme");
  const pausedNow = useRef(paused);
  pausedNow.current = paused;

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!canvas.current || !context) return;
    const still = motion === "off" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    return animate(canvas.current, context, { under, still, isPaused: () => pausedNow.current });
    // Starts again in another theme, because the bits have another colour there.
  }, [motion, theme, under]);

  return (
    <div className="bits" aria-hidden="true">
      <canvas ref={canvas} />
    </div>
  );
}

type Options = { under: Props["under"]; still: boolean; isPaused: () => boolean };

function animate(canvas: HTMLCanvasElement, context: CanvasRenderingContext2D, options: Options) {
  let width = 0;
  let height = 0;
  let cell = 0;
  let written = ""; // what the date bits show, and where
  let sprites: Record<"0" | "1", HTMLCanvasElement> | undefined;
  let dateBits: DateBit[] = [];
  let leaving: Particle[] = [];
  let pointer: { x: number; y: number } | undefined;
  let pausedSince: number | undefined;
  const floating: Particle[] = [];

  function resize() {
    const box = canvas.getBoundingClientRect();
    const scale = Math.min(devicePixelRatio, 2);
    width = box.width;
    height = box.height;
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    context.scale(scale, scale);
    arrange();
    floating.length = 0;
    for (let i = 0; i < FLOATING; i++) {
      floating.push({
        x: Math.random() * width,
        y: Math.random() * height,
        alpha: FLOATING_ALPHA * (0.4 + 0.6 * Math.random()),
        speed: 4 + 10 * Math.random(),
        value: Math.random() < 0.5 ? "0" : "1",
      });
    }
  }

  /** A row is as high as a cell, and a column is narrower, like letters in a terminal. */
  function setCell(size: number) {
    if (size === cell && sprites) return;
    cell = size;
    const scale = Math.min(devicePixelRatio, 2);
    sprites = { "0": sprite("0", scale), "1": sprite("1", scale) };
  }

  /** Drawing a small picture is much cheaper than drawing text. */
  function sprite(value: string, scale: number): HTMLCanvasElement {
    const picture = document.createElement("canvas");
    picture.width = picture.height = Math.ceil(cell * 1.3 * scale);
    const pen = picture.getContext("2d");
    if (pen) {
      const style = getComputedStyle(canvas);
      pen.scale(scale, scale);
      pen.fillStyle = style.color;
      pen.font = `500 ${cell * 1.25}px ${style.fontFamily}`;
      pen.textAlign = "center";
      pen.textBaseline = "middle";
      pen.fillText(value, cell * 0.65, cell * 0.7);
    }
    return picture;
  }

  /** Give the bits their places, if the time, the size or the free space changed. */
  function arrange() {
    const [day, time] = dateLines(new Date());
    const margin = Math.min(MARGIN, width / 20);
    const box = canvas.getBoundingClientRect();
    const free =
      height - margin - ((options.under.current?.getBoundingClientRect().bottom ?? 0) - box.top);

    // Two large lines if there is room for them, or else one line.
    let next = "";
    let drawing = drawWithBits([]);
    let left = 0;
    let top = 0;
    for (const lines of [[day, time], [`${day} ${time}`]]) {
      drawing = drawWithBits(lines);
      const widest = (width - 2 * margin) / drawing.columns / NARROW;
      const size = Math.floor(Math.min(18, height / 50, widest));
      if (size < SMALLEST || drawing.rows * size > free) continue;
      setCell(size);
      left = Math.round((width - drawing.columns * size * NARROW) / 2);
      top = Math.round(height - drawing.rows * size - margin);
      next = `${lines} ${left} ${top} ${size}`;
      break;
    }
    if (!sprites) setCell(12);
    if (next === written) return;
    written = next;

    const places = next ? drawing.bits : [];
    leaving.push(...dateBits.slice(places.length));
    dateBits = places.map(({ column, row, value }, index) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      alpha: 0,
      ...dateBits[index],
      speed: 2.5 + 3 * Math.random(),
      value,
      toX: left + column * cell * NARROW,
      toY: top + row * cell,
    }));
  }

  /** Move everything by this many seconds. Says whether the date is still forming. */
  function move(seconds: number): boolean {
    let busy = leaving.length > 0;
    for (const bit of floating) {
      bit.y -= bit.speed * seconds;
      if (bit.y < -cell) Object.assign(bit, { x: Math.random() * width, y: height });
    }
    for (const bit of dateBits) {
      let { toX, toY } = bit;
      if (pointer) {
        const distance = Math.hypot(toX - pointer.x, toY - pointer.y) || 1;
        const push = Math.max(0, REACH - distance) / distance;
        toX += (toX - pointer.x) * push;
        toY += (toY - pointer.y) * push;
      }
      const part = 1 - Math.exp(-bit.speed * seconds);
      busy ||= Math.abs(toX - bit.x) + Math.abs(toY - bit.y) > 0.5;
      bit.x += (toX - bit.x) * part;
      bit.y += (toY - bit.y) * part;
      bit.alpha += (DATE_ALPHA - bit.alpha) * part;
    }
    for (const bit of leaving) {
      bit.y -= 40 * bit.speed * seconds;
      bit.alpha -= 1.2 * seconds;
    }
    leaving = leaving.filter((bit) => bit.alpha > 0);
    return busy;
  }

  function draw() {
    if (!sprites) return;
    context.clearRect(0, 0, width, height);
    const size = cell * 1.3;
    for (const bits of [floating, leaving, dateBits]) {
      for (const bit of bits) {
        context.globalAlpha = bit.alpha;
        context.drawImage(sprites[bit.value], bit.x, bit.y, size, size);
      }
    }
  }

  let timer = 0;
  let frame = 0;
  let last = performance.now();
  let arrangedAt = 0;

  function step(now: number) {
    const seconds = Math.min((now - last) / 1000, 0.1);
    last = now;
    if (now - arrangedAt > 250) {
      arrangedAt = now;
      arrange();
    }
    if (options.still) {
      move(60); // straight to the end
      draw();
      return next(1000);
    }
    const busy = move(seconds);
    draw();
    pausedSince = options.isPaused() ? (pausedSince ?? now) : undefined;
    // Not at once: the date first has to make room for what appeared on the page.
    const holding = pausedSince !== undefined && now - pausedSince > 1500;
    next(holding ? 1000 : 1000 / (busy ? BUSY : CALM));
  }

  function next(milliseconds: number) {
    timer = window.setTimeout(() => {
      frame = requestAnimationFrame(step); // never runs while the tab is hidden
    }, milliseconds);
  }

  function onPointer(event: PointerEvent) {
    const box = canvas.getBoundingClientRect();
    pointer = { x: event.clientX - box.left, y: event.clientY - box.top };
  }

  const observer = new ResizeObserver(resize);
  resize();
  observer.observe(canvas);
  if (!options.still) window.addEventListener("pointermove", onPointer, { passive: true });
  // The sprites need the font. Without it they would be drawn in another one.
  document.fonts.ready.then(() => {
    sprites = undefined;
    resize();
  });
  frame = requestAnimationFrame(step);
  return () => {
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    observer.disconnect();
    window.removeEventListener("pointermove", onPointer);
  };
}
