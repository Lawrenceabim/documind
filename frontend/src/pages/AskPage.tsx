import { useId, useRef, useState } from "react";
import { Link, useOutletContext } from "react-router";
import { type Answer, type Exchange, useExchanges } from "../api/answers";
import {
  type Passage,
  type Topic,
  useDocuments,
  useLanguageModel,
  useTopics,
} from "../api/queries";
import type { Place } from "../components/Shell";
import { Source, SourceHead } from "../components/Source";
import { Trace, TracePlan } from "../components/Trace";
import { Empty, Marked, Problem, Section, Status } from "../components/ui";
import { markQuote, markWords, questionAbout, snippetOf, splitCitations } from "../lib/text";

export function AskPage() {
  const { path } = useOutletContext<Place>();
  const { exchanges, ask } = useExchanges(path);
  const documents = useDocuments(path);
  const model = useLanguageModel();
  const hasNone = documents.data?.pages[0]?.results.length === 0;
  const topics = useTopics(path).data ?? [];
  const asked = new Set(exchanges.map((exchange) => exchange.question));
  const open = topics.filter(({ heading }) => !asked.has(questionAbout(heading)));
  const input = useRef<HTMLTextAreaElement>(null);

  // Only fills in the question. An answer takes a while, so there is time to change it first.
  function suggest(question: string) {
    if (!input.current) return;
    input.current.value = question;
    input.current.focus();
  }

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
            ref={input}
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
        <div className="start">
          {open.length > 0 && (
            <Section title="Start with one of these" note="Taken from headings in your documents.">
              <Suggestions topics={open} onPick={suggest} />
            </Section>
          )}
          <Section title="How an answer is made" note="Questions and answers are not stored.">
            <TracePlan />
          </Section>
        </div>
      )}
      {exchanges.map((exchange) => (
        <ExchangeView key={exchange.id} exchange={exchange} />
      ))}
      {exchanges.length > 0 && open.length > 0 && (
        <Section title="Ask next">
          <Suggestions topics={open.slice(0, 4)} onPick={suggest} />
        </Section>
      )}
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
  const { question, answer, error, passages } = exchange;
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
        </div>
        <Trace exchange={exchange} />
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

const FIRST = 3;

/** What the model reads. It is there while the answer is being written, and as evidence after. */
function Candidates({ exchange, passages }: { exchange: Exchange; passages: Passage[] }) {
  const { answer, error, question } = exchange;
  // Next to real sources, the rest is only background.
  if (answer?.answered) {
    return (
      <details className="more">
        <summary>All {passages.length} passages from search</summary>
        <CandidateList passages={passages} question={question} />
      </details>
    );
  }
  const rest = passages.length - FIRST;
  return (
    <>
      <h3>{!answer && !error ? "The model is reading these passages" : "Closest passages"}</h3>
      <CandidateList passages={passages.slice(0, FIRST)} question={question} />
      {rest > 0 && (
        <details className="more">
          <summary>{rest} more</summary>
          <CandidateList passages={passages.slice(FIRST)} question={question} start={FIRST} />
        </details>
      )}
    </>
  );
}

type CandidateListProps = { passages: Passage[]; question: string; start?: number };

function CandidateList({ passages, question, start = 0 }: CandidateListProps) {
  return (
    <ol className="candidates" start={start + 1}>
      {passages.map((passage, index) => (
        <li key={passage.chunk_id}>
          <details>
            <summary>
              <SourceHead
                passage={passage}
                badge={<span className="rank">{start + index + 1}</span>}
              />
              <span className="snippet">
                <Marked pieces={snippetOf(passage, question)} />
              </span>
            </summary>
            <p className="passage">
              <Marked pieces={markWords(passage.text, question)} />
            </p>
          </details>
        </li>
      ))}
    </ol>
  );
}

type SuggestionsProps = { topics: Topic[]; onPick: (question: string) => void };

function Suggestions({ topics, onPick }: SuggestionsProps) {
  return (
    <ul className="suggestions">
      {topics.map(({ heading, document_name }) => (
        <li key={`${document_name} ${heading}`}>
          <button type="button" className="quiet" onClick={() => onPick(questionAbout(heading))}>
            <span>{questionAbout(heading)}</span>
            <small>{document_name}</small>
          </button>
        </li>
      ))}
    </ul>
  );
}
