/** How long a scene takes to read all its pages. */
export const SCAN_SECONDS = 2.4;

export const clamp = (value: number, low = 0, high = 1) => Math.min(high, Math.max(low, value));

export const mix = (from: number, to: number, part: number) => from + (to - from) * part;

export const smooth = (low: number, high: number, value: number) => {
  const part = clamp((value - low) / (high - low));
  return part * part * (3 - 2 * part);
};

/** Moves a value towards a goal, as fast on a slow screen as on a fast one. */
export const ease = (from: number, to: number, rate: number, seconds: number) =>
  from + (to - from) * (1 - Math.exp(-rate * seconds));
