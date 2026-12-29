/** Where the bits of the brain are. Pure arithmetic, so it needs no graphics card. */

import { smooth } from "./math";

export type Spot = {
  at: [number, number, number];
  /** Which way the surface faces there. */
  out: [number, number, number];
  /** 0 deep in a fold, 1 on top of one. */
  light: number;
};

type Random = () => number;

/** Always the same "random" numbers, so the brain looks the same on every visit. */
export function seeded(seed: number): Random {
  let state = seed;
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}

function hash(x: number, y: number, z: number) {
  const value = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453;
  return value - Math.floor(value);
}

/** Perlin noise: a smooth field of hills and valleys around 0. */
export function noise(x: number, y: number, z: number): number {
  const [i, j, k] = [Math.floor(x), Math.floor(y), Math.floor(z)];
  const [u, v, w] = [x - i, y - j, z - k];
  const fade = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);
  let sum = 0;
  for (const a of [0, 1]) {
    for (const b of [0, 1]) {
      for (const c of [0, 1]) {
        const angle = hash(i + a, j + b, k + c) * 2 * Math.PI;
        const up = hash(k + c + 5, i + a + 3, j + b + 1) * 2 - 1;
        const flat = Math.sqrt(1 - up * up);
        const slope =
          flat * Math.cos(angle) * (u - a) + up * (v - b) + flat * Math.sin(angle) * (w - c);
        const share =
          (a ? fade(u) : 1 - fade(u)) * (b ? fade(v) : 1 - fade(v)) * (c ? fade(w) : 1 - fade(w));
        sum += slope * share;
      }
    }
  }
  return sum;
}

function direction(random: Random): [number, number, number] {
  const y = random() * 2 - 1;
  const angle = random() * 2 * Math.PI;
  const flat = Math.sqrt(1 - y * y);
  return [flat * Math.cos(angle), y, flat * Math.sin(angle)];
}

/** The folds follow the winding lines where the noise crosses 0. Few bits land in them. */
function onBrain(random: Random): Spot {
  for (;;) {
    const [a, b, c] = direction(random);
    const side = a < 0 ? -1 : 1;
    const tall = b < 0 ? 0.5 : 0.7;
    const front = Math.max(0, c);
    const x = a * 0.74 * (1 - 0.16 * front);
    const z = c * 0.98;
    let y = b * tall * (1 - 0.1 * front);
    const isTemple = b < -0.1 && Math.abs(a) > 0.45 && c > -0.35 && c < 0.6;
    if (isTemple) y -= 0.1 * smooth(0.45, 0.8, Math.abs(a));

    const gap = Math.exp(-((a / 0.085) ** 2)) * smooth(-0.35, 0.1, b); // between the two halves
    const bendX = 0.5 + noise(x * 2.6 + 9, y * 2.6, z * 2.6 + side * 4);
    const bendY = 0.5 + noise(x * 2.6, y * 2.6 + 31, z * 2.6 + side * 7);
    const field = noise(
      x * 4.4 + bendX * 3 + side * 11,
      y * 4.4 + bendY * 3,
      z * 4.4 + bendX * 2.2,
    );
    const height = smooth(0.012, 0.085, Math.abs(field));
    if (random() > 0.04 + 0.96 * height * (1 - gap * 0.85)) continue;
    const size = 0.93 + 0.085 * height - gap * 0.2;
    return {
      at: [x * size + side * 0.022, y * size + 0.12, z * size],
      out: [a / 0.74, b / tall, c / 0.98],
      light: 0.25 + 0.75 * height,
    };
  }
}

function onCerebellum(random: Random): Spot {
  for (;;) {
    const [a, b, c] = direction(random);
    const stripe = 0.5 + 0.5 * Math.sin((b + 0.12 * Math.sin(a * 3)) * 34);
    if (random() > 0.08 + stripe) continue;
    return {
      at: [a * 0.46, b * 0.25 - 0.36, c * 0.32 - 0.62],
      out: [a, b, c],
      light: 0.2 + 0.6 * stripe,
    };
  }
}

function onStem(random: Random): Spot {
  const down = random();
  const angle = random() * 2 * Math.PI;
  const radius = 0.13 - 0.045 * down;
  const [x, z] = [Math.cos(angle), Math.sin(angle)];
  return {
    at: [x * radius, -0.32 - down * 0.5, z * radius - 0.26 - down * 0.12],
    out: [x, 0, z],
    light: 0.6 - 0.5 * down,
  };
}

export function brain(count: number, random: Random): Spot[] {
  return Array.from({ length: count }, (_, index) => {
    if (index < count * 0.84) return onBrain(random);
    return index < count * 0.96 ? onCerebellum(random) : onStem(random);
  });
}
