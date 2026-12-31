import { type ReactNode, useEffect, useState } from "react";
import { type Exchange, fullQuestionOf } from "../api/answers";
import { countPassages, formatDuration } from "../lib/text";

type State = "next" | "now" | "done" | "failed";
type Step = { name: string; detail: ReactNode; state: State; time?: ReactNode };

/** The three steps from question to answer, as they happen and with the time each one took. */
export function Trace({ exchange }: { exchange: Exchange }) {
  return <Steps steps={stepsOf(exchange)} />;
}

/** The same steps before there is a question. */
export function TracePlan() {
  return (
    <Steps
      steps={[
        {
          name: "Search",
          detail: "Finds the 8 passages that fit the question best, by meaning and by words.",
          state: "next",
        },
        {
          name: "Read and write",
          detail:
            "The language model writes an answer and copies the words that prove it. On an ordinary computer this takes 10 seconds to 2 minutes, with a hosted model a few seconds.",
          state: "next",
        },
        {
          name: "Check the quotes",
          detail: "Code looks for every quote in its passage. If one is not there, no answer.",
          state: "next",
        },
      ]}
    />
  );
}

function Steps({ steps }: { steps: Step[] }) {
  return (
    <ol className="trace">
      {steps.map(({ name, detail, state, time }) => (
        <li key={name} className={state}>
          <span className="trace-name">{name}</span>
          {time && <code>{time}</code>}
          <span className="trace-detail">{detail}</span>
        </li>
      ))}
    </ol>
  );
}

function stepsOf(exchange: Exchange): Step[] {
  const { question, earlier, askedAt, finishedAt, passages, searchMs, answer, error } = exchange;
  const seconds = finishedAt && formatDuration(finishedAt - askedAt);
  const reason = answer?.no_answer_reason;
  const quotes = answer?.citations.length ?? 0;
  const searched = passages !== undefined || answer !== undefined;

  const search: Step = {
    name: "Search",
    detail: passages ? `${countPassages(passages.length)} found` : searched ? "Done" : "Searching",
    state: searched ? "done" : error ? "failed" : "now",
    time: searchMs !== undefined && formatDuration(searchMs),
  };
  const write: Step = { name: "Read and write", detail: "", state: "next" };
  const check: Step = { name: "Check the quotes", detail: "", state: "next" };

  if (error) {
    write.state = "failed";
    write.detail = "No answer came back";
    write.time = seconds;
  } else if (reason === "nothing_found") {
    write.detail = "Skipped, because there was nothing to read";
  } else if (answer) {
    write.state = "done";
    write.detail =
      reason === "not_in_passages" ? "The passages do not answer the question" : answer.model;
    write.time = seconds;
    if (reason === "failed_checks") {
      check.state = "failed";
      check.detail = "A quote was not in its passage, so the answer was thrown away";
    } else if (reason) {
      check.detail = "Skipped, because there was nothing to check";
    } else {
      check.state = "done";
      check.detail = quotes === 1 ? "The quote is in its passage" : `All ${quotes} quotes found`;
    }
  } else if (searched) {
    write.state = "now";
    write.detail = "The model reads the passages, then writes. This can take up to 2 minutes.";
    write.time = <Elapsed since={askedAt} />;
  }
  if (earlier.length === 0) return [search, write, check];

  // The API does all steps of a follow-up in one go, so they cannot be shown one by one.
  const understand: Step = { name: "Understand the question", detail: "", state: "now" };
  if (answer) {
    understand.state = "done";
    understand.detail =
      fullQuestionOf(exchange) === question
        ? "It was already complete"
        : "Made complete with your earlier questions";
  } else if (error) {
    understand.state = "failed";
    write.state = "next";
    write.detail = "";
    write.time = undefined;
    understand.detail = "No answer came back";
    understand.time = seconds;
    search.state = "next";
    search.detail = "";
  } else {
    understand.detail =
      "The model reads your earlier questions first. With search and writing, this can take up to 3 minutes.";
    understand.time = <Elapsed since={askedAt} />;
    search.state = "next";
    search.detail = "";
  }
  return [understand, search, write, check];
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  // Hidden from screen readers, which would otherwise read out every second.
  return <span aria-hidden="true">{Math.max(0, Math.round((now - since) / 1000))} s</span>;
}
