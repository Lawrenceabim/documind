import { useEffect, useId, useState } from "react";
import { Link, useOutletContext } from "react-router";
import { type Answer, type Exchange, useExchanges } from "../api/answers";
import { useDocuments } from "../api/queries";
import type { Place } from "../components/Shell";
import { Source } from "../components/Source";
import { Empty, Loading, Problem } from "../components/ui";
import { markQuote, splitCitations } from "../lib/text";

export function AskPage() {
  const { path } = useOutletContext<Place>();
  const { exchanges, ask } = useExchanges(path);
  const documents = useDocuments(path);
  const hasNone = documents.data?.pages[0]?.results.length === 0;

  return (
    <section>
      <form
        className="question"
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const question = String(new FormData(form).get("question")).trim();
          if (!question) return;
          ask(question);
          form.reset();
        }}
      >
        <label htmlFor="question">Ask a question about these documents</label>
        <textarea
          id="question"
          name="question"
          rows={2}
          required
          maxLength={1000}
          onKeyDown={(event) => {
            // isComposing: Enter also confirms a word in Chinese or Japanese keyboards.
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <div className="field-row">
          <p>Answers come only from your documents. They are cleared when you close the page.</p>
          <button type="submit">Ask</button>
        </div>
      </form>
      {hasNone && (
        <Empty title="There is nothing to ask about yet">
          <p>
            <Link to="../documents">Upload a document</Link> first.
          </p>
        </Empty>
      )}
      <div aria-live="polite">
        {exchanges.map((exchange) => (
          <ExchangeView key={exchange.id} exchange={exchange} />
        ))}
      </div>
    </section>
  );
}

function ExchangeView({ exchange }: { exchange: Exchange }) {
  const { question, askedAt, answer, error } = exchange;
  return (
    <article className="exchange">
      <h2>{question}</h2>
      {answer && <AnswerView answer={answer} />}
      <Problem error={error} />
      {!answer && !error && <Waiting since={askedAt} />}
    </article>
  );
}

function Waiting({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const seconds = Math.max(0, Math.round((now - since) / 1000));
  return (
    <>
      <Loading>Reading your documents</Loading>
      {/* Hidden from screen readers, which would otherwise read out every second. */}
      <p className="elapsed" aria-hidden="true">
        {seconds} s. The model runs on your own computer, so this can take half a minute.
      </p>
    </>
  );
}

export function AnswerView({ answer }: { answer: Answer }) {
  const id = useId();
  const numbers = answer.citations.map((citation) => citation.number);
  const sourceId = (number: number) => `${id}-source-${number}`;

  function show(number: number) {
    const source = document.getElementById(sourceId(number));
    source?.scrollIntoView({ block: "nearest" });
    source?.focus();
  }

  return (
    <>
      <p className={answer.answered ? "answer" : "answer unknown"}>
        {splitCitations(answer.answer, numbers).map((part, index) =>
          "citation" in part ? (
            <button
              key={index}
              type="button"
              className="cite"
              aria-label={`Source ${part.citation}`}
              onClick={() => show(part.citation)}
            >
              {part.citation}
            </button>
          ) : (
            part.text
          ),
        )}
      </p>
      {answer.citations.length > 0 && (
        <ol className="sources" aria-label="Sources">
          {answer.citations.map(({ number, quote, passage }) => (
            <li key={number} id={sourceId(number)} tabIndex={-1}>
              <Source
                passage={passage}
                pieces={markQuote(passage.text, quote)}
                badge={<span className="cite">{number}</span>}
              />
            </li>
          ))}
        </ol>
      )}
    </>
  );
}
