import { expect, test } from "vitest";
import { EXAMPLES } from "./example";

test("every example has a quote from its page, except the one without an answer", () => {
  const proofs = EXAMPLES.map(({ story }) => story.proof);
  expect(proofs.map(Boolean)).toEqual([true, true, true, false]);
  for (const { story } of EXAMPLES) {
    const { proof, sheets } = story;
    if (proof) expect(sheets[proof.sheet]?.text).toContain(proof.quote);
  }
});
