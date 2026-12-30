import { expect, test } from "vitest";
import { type Answer, type Exchange, earlierTurns, fullQuestionOf } from "./answers";

const answer = (question: string, text: string, answered = true): Answer => ({
  question,
  answered,
  answer: text,
  citations: [],
  no_answer_reason: answered ? null : "not_in_passages",
  model: "test",
});
const exchange = (id: number, rest: Partial<Exchange> = {}): Exchange => ({
  id,
  question: `Question ${id}`,
  earlier: [],
  askedAt: 0,
  ...rest,
});

test("a follow-up is sent with the last three questions, in full and oldest first", () => {
  const exchanges = [
    exchange(1),
    exchange(2, { answer: answer("Question 2 about Paris", "190 euros. [1]") }),
    // "I don't know" says nothing that helps to understand the next question.
    exchange(3, { answer: answer("Question 3", "I don't know.", false) }),
    exchange(4), // still waiting, or failed
  ];
  expect(earlierTurns(exchanges)).toEqual([
    { question: "Question 2 about Paris", answer: "190 euros. [1]" },
    { question: "Question 3", answer: "" },
    { question: "Question 4", answer: "" },
  ]);
  expect(earlierTurns([])).toEqual([]);
});

test("until the answer is there, the full question is the one that was typed", () => {
  expect(fullQuestionOf(exchange(1))).toBe("Question 1");
});
