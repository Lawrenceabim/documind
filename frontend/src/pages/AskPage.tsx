import { useEffect, useId, useState } from "react";
import { Link, useOutletContext } from "react-router";
import { type Answer, type Exchange, useExchanges } from "../api/answers";
import { type Passage, useDocuments, useLanguageModel } from "../api/queries";
import type { Place } from "../components/Shell";
import { Source, SourceHead } from "../components/Source";
import { Empty, Loading, Problem, Status } from "../components/ui";
import { markQuote, splitCitations } from "../lib/text";

export function AskPage() {
  const { path } = useOutletContext<Place>();
  const { exchanges, ask } = useExchanges(path);
  const documents = useDocuments(path);
  const model = useLanguageModel();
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
        <div className="field-row">
          <textarea
            id="question"
            name="question"
            rows={1}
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
          <button type="submit">Ask</button>
        </div>
      </form>
      {model.data && !model.data.ready && <ModelNotReady name={model.data.name} />}
      {hasNone && (
        <Empty title="There is nothing to ask about yet">
          <p>
            <Link to="../documents">Upload a document</Link> first.
          </p>
        </Empty>
      )}
      {!hasNone && exchanges.length === 0 && (
        <Empty title="How an answer is made">
          <ol className="steps">
            <li>Search picks the 8 passages that match the question best.</li>
            <li>The language model writes an answer and copies the words that prove it.</li>
            <li>Code checks that each quote is really in its passage. If one is not, no answer.</li>
          </ol>
          <p>Questions and answers are not stored. They are gone when you close the page.</p>
        </Empty>
      )}
      {exchanges.map((exchange) => (
        <ExchangeView key={exchange.id} exchange={exchange} />
      ))}
    </section>
  );
}

function ModelNotReady({ name }: { name: string }) {
  return (
    <div className="notice" role="status">
      <Status tone="wait">The language model is not ready</Status>
      <p>
        <code>{name}</code> may still be downloading or starting. The first download is several
        gigabytes. This page notices by itself when it is ready, and search works in the meantime.
        To see the progress, run <code>docker compose logs llm-download</code>.
      </p>
    </div>
  );
}

function ExchangeView({ exchange }: { exchange: Exchange }) {
  const { question, askedAt, finishedAt, answer, error, passages } = exchange;
  const id = useId();
  const [shown, setShown] = useState<number>();
  const sourceId = (number: number) => `${id}-source-${number}`;

  function show(number: number) {
    setShown(number);
    const source = document.getElementById(sourceId(number));
    source?.scrollIntoView({ block: "nearest" });
    source?.focus({ preventScroll: true });
  }

  return (
    <article className="exchange">
      <div className="exchange-answer">
        <h2>{question}</h2>
        <div aria-live="polite">
          {answer && <AnswerText answer={answer} shown={shown} onShow={show} />}
          <Problem error={error} />
          {!answer && !error && <Loading>{passages ? "Writing" : "Searching"}</Loading>}
        </div>
        {answer && finishedAt ? (
          <AnswerFacts answer={answer} seconds={(finishedAt - askedAt) / 1000} />
        ) : (
          !error && <Elapsed since={askedAt} />
        )}
      </div>
      <div className="exchange-sources">
        {answer && answer.citations.length > 0 && (
          <>
            <h3>Sources</h3>
            <ol className="sources" aria-label="Sources">
              {answer.citations.map(({ number, quote, passage }) => (
                <li
                  key={number}
                  id={sourceId(number)}
                  tabIndex={-1}
                  className={number === shown ? "shown" : undefined}
                >
                  <Source
                    passage={passage}
                    pieces={markQuote(passage.text, quote)}
                    badge={<span className="cite">{number}</span>}
                  />
                </li>
              ))}
            </ol>
          </>
        )}
        {passages && passages.length > 0 && <Candidates exchange={exchange} passages={passages} />}
      </div>
    </article>
  );
}

type AnswerTextProps = { answer: Answer; shown?: number; onShow: (number: number) => void };

function AnswerText({ answer, shown, onShow }: AnswerTextProps) {
  const numbers = answer.citations.map((citation) => citation.number);
  return (
    <p className={answer.answered ? "answer" : "answer unknown"}>
      {splitCitations(answer.answer, numbers).map((part, index) =>
        "citation" in part ? (
          <button
            key={index}
            type="button"
            className="cite"
            aria-label={`Source ${part.citation}`}
            aria-pressed={part.citation === shown}
            onClick={() => onShow(part.citation)}
          >
            {part.citation}
          </button>
        ) : (
          part.text
        ),
      )}
    </p>
  );
}

const REASONS = {
  nothing_found: "Search found nothing, so the model was not asked",
  not_in_passages: "The model read the passages and found no answer",
  failed_checks: "A quote was not in its passage, so the answer was thrown away",
};

function AnswerFacts({ answer, seconds }: { answer: Answer; seconds: number }) {
  const quotes = answer.citations.length;
  return (
    <dl className="answer-facts">
      <div>
        <dt>{answer.answered ? "Check" : "Reason"}</dt>
        <dd>
          {answer.no_answer_reason ? (
            REASONS[answer.no_answer_reason]
          ) : (
            <Status tone="ok">
              {quotes === 1 ? "Quote found in its passage" : `All ${quotes} quotes found`}
            </Status>
          )}
        </dd>
      </div>
      <div>
        <dt>Model</dt>
        <dd>
          <code>{answer.model}</code>
        </dd>
      </div>
      <div>
        <dt>Time</dt>
        <dd>
          <code>{seconds.toFixed(1)} s</code>
        </dd>
      </div>
    </dl>
  );
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  // Hidden from screen readers, which would otherwise read out every second.
  return (
    <p className="elapsed" aria-hidden="true">
      <code>{Math.max(0, Math.round((now - since) / 1000))} s</code> The model runs on this
      computer. Most answers take 10 to 60 seconds, and questions take turns.
    </p>
  );
}

/** What the model reads. It is there while the answer is being written, and as evidence after. */
function Candidates({ exchange, passages }: { exchange: Exchange; passages: Passage[] }) {
  const { answer, error } = exchange;
  const title = !answer && !error ? "The model is reading these passages" : "Passages from search";
  const list = (
    <ol className="candidates">
      {passages.map((passage, index) => (
        <li key={passage.chunk_id}>
          <details>
            <summary>
              <SourceHead passage={passage} badge={<span className="rank">{index + 1}</span>} />
            </summary>
            <p className="passage">{passage.text}</p>
          </details>
        </li>
      ))}
    </ol>
  );
  // Next to real sources, the rest is only background.
  return answer?.answered ? (
    <details className="more">
      <summary>All {passages.length} passages from search</summary>
      {list}
    </details>
  ) : (
    <>
      <h3>{title}</h3>
      {list}
    </>
  );
}
