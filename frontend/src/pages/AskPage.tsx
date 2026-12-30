import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useOutletContext } from "react-router";
import { type Answer, type Exchange, fullQuestionOf, useExchanges } from "../api/answers";
import {
  type Passage,
  type Topic,
  useDocuments,
  useLanguageModel,
  useSession,
  useTopics,
} from "../api/queries";
import { asLanguage, LanguageChoice } from "../components/LanguageChoice";
import { NoDocuments } from "../components/NoDocuments";
import { Scene } from "../components/Scene";
import type { Place } from "../components/Shell";
import { Source, SourceHead } from "../components/Source";
import { Trace, TracePlan } from "../components/Trace";
import { Marked, Problem, Section, Status } from "../components/ui";
import {
  formatTime,
  markQuote,
  markWords,
  questionAbout,
  searchWords,
  shortPlaceOf,
  snippetOf,
  splitCitations,
} from "../lib/text";
import type { Story } from "../scene/stage";

/** The source that the scene shows: a number in one of the answers. */
type Focus = { exchange: number; source: number };

export function AskPage() {
  const { path, name } = useOutletContext<Place>();
  const { exchanges, ask, startAgain } = useExchanges(path);
  const documents = useDocuments(path);
  const model = useLanguageModel();
  const isDemo = useSession().data?.user?.is_demo;
  const hasNone = documents.data?.pages[0]?.results.length === 0;
  const topics = useTopics(path).data ?? [];
  const asked = new Set(exchanges.map((exchange) => exchange.question));
  const open = topics.filter(({ heading }) => !asked.has(questionAbout(heading)));
  const input = useRef<HTMLTextAreaElement>(null);
  const [focus, setFocus] = useState<Focus>();
  const story = useMemo(() => storyOf(name, exchanges, focus), [name, exchanges, focus]);

  const newest = exchanges.at(-1)?.id;
  const isConversation = exchanges.length > 1;

  // The newest question is at the bottom, also after coming back from another page.
  useEffect(() => {
    if (newest !== undefined && isConversation) {
      document.getElementById(`exchange-${newest}`)?.scrollIntoView({ block: "start" });
    }
  }, [newest, isConversation]);

  // Only fills in the question. An answer takes a while, so there is time to change it first.
  function suggest(question: string) {
    if (!input.current) return;
    input.current.value = question;
    input.current.focus();
  }

  if (hasNone) return <NoDocuments />;
  return (
    <section className="ask">
      <div>
        {exchanges.map((exchange) => (
          <ExchangeView
            key={exchange.id}
            exchange={exchange}
            isNewest={exchange.id === newest}
            shown={focus?.exchange === exchange.id ? focus.source : undefined}
            onShow={(source) => setFocus({ exchange: exchange.id, source })}
          />
        ))}
        {exchanges.length > 0 && open.length > 0 && (
          <Section title="Ask next">
            <Suggestions topics={open.slice(0, 4)} onPick={suggest} />
          </Section>
        )}
        {model.data && !model.data.ready && <ModelNotReady name={model.data.name} />}
        <form
          className={exchanges.length > 0 ? "question docked" : "question"}
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const fields = new FormData(form);
            const question = String(fields.get("question")).trim();
            if (!question) return;
            ask(question, asLanguage(fields.get("language")));
            setFocus(undefined); // the scene follows the new question
            if (input.current) input.current.value = ""; // the language stays
          }}
        >
          <label htmlFor="question">Ask a question about these documents</label>
          <label htmlFor="answer-language">Answer in</label>
          <textarea
            ref={input}
            id="question"
            name="question"
            rows={1}
            required
            maxLength={1000}
            placeholder={exchanges.length > 0 ? "A follow-up, or something new" : undefined}
            onKeyDown={(event) => {
              // isComposing: Enter also confirms a word in Chinese or Japanese keyboards.
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <LanguageChoice />
          <button type="submit">Ask</button>
          {exchanges.length > 0 && (
            <button
              type="button"
              className="quiet again"
              onClick={() => {
                startAgain();
                setFocus(undefined);
                input.current?.focus();
              }}
            >
              New conversation
            </button>
          )}
        </form>
        {exchanges.length === 0 && (
          <div className="start">
            {open.length > 0 && (
              <Section
                title="Start with one of these"
                note={isDemo ? undefined : "Taken from headings in your documents."}
              >
                <Suggestions topics={open} onPick={suggest} />
              </Section>
            )}
            <Section title="How an answer is made" note="Follow-ups work too. Nothing is stored.">
              <TracePlan />
            </Section>
          </div>
        )}
      </div>
      <div
        className={`ask-scene ${exchanges.length === 0 ? "idle" : isConversation ? "long" : ""}`}
      >
        <Scene kind={exchanges.length > 0 ? "laser" : "mind"} story={story} />
      </div>
    </section>
  );
}

const SHEETS = 5;

/** What the scene shows: the best passages as pages, and the quote that an answer rests on. */
function storyOf(name: string, exchanges: Exchange[], focus?: Focus): Story {
  const newest = exchanges.at(-1);
  const exchange = exchanges.find(({ id }) => id === focus?.exchange) ?? newest;
  if (!newest || !exchange) return { sheets: [], run: 0, words: name };
  const { answer, error, passages = [] } = exchange;
  const citations = answer?.citations ?? [];
  const citation = citations.find(({ number }) => number === focus?.source) ?? citations[0];

  const pages = passages.slice(0, SHEETS);
  const isCited = (page: Passage) => page.chunk_id === citation?.passage.chunk_id;
  if (citation && !pages.some(isCited)) pages.splice(SHEETS - 1, 1, citation.passage);
  return {
    run: newest.id,
    words: searchWords(fullQuestionOf(exchange)).join(" "),
    waiting: !answer && !error,
    sheets: pages.map((page) => ({
      key: page.chunk_id,
      name: page.document_name,
      place: shortPlaceOf(page) || page.document_name,
      text: page.text,
      headings: page.section_path,
    })),
    proof: citation && { sheet: pages.findIndex(isCited), quote: citation.quote },
  };
}

function ModelNotReady({ name }: { name: string }) {
  const isDemo = useSession().data?.user?.is_demo;
  if (isDemo) {
    return (
      <div className="notice" role="status">
        <Status tone="wait">The language model does not reply right now</Status>
        <p>Search works in the meantime. This page notices by itself when the model is back.</p>
      </div>
    );
  }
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

type ExchangeViewProps = {
  exchange: Exchange;
  isNewest: boolean;
  shown?: number;
  onShow: (source: number) => void;
};

function ExchangeView({ exchange, isNewest, shown, onShow }: ExchangeViewProps) {
  const { question, language, askedAt, answer, error, passages } = exchange;
  const id = useId();
  const evidence = useRef<HTMLDetailsElement>(null);
  const full = fullQuestionOf(exchange);
  const sourceId = (number: number) => `${id}-source-${number}`;

  function show(number: number) {
    onShow(number);
    if (evidence.current) evidence.current.open = true;
    const source = document.getElementById(sourceId(number));
    source?.scrollIntoView({ block: "nearest" });
    source?.focus({ preventScroll: true });
  }

  const sources = (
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
  );

  return (
    <article className="exchange" id={`exchange-${exchange.id}`}>
      <div className="exchange-answer">
        <div className="asked">
          <h2>{question}</h2>
          <time
            dateTime={new Date(askedAt).toISOString()}
            title={new Date(askedAt).toLocaleString()}
          >
            {formatTime(askedAt)}
          </time>
        </div>
        {full !== question && <p className="understood">Understood as: {full}</p>}
        <div aria-live="polite" lang={answer ? language : undefined}>
          {answer && <AnswerText answer={answer} shown={shown} onShow={show} />}
          <Problem error={error} />
        </div>
        {isNewest && <Trace exchange={exchange} />}
      </div>
      {isNewest ? (
        sources
      ) : (
        // Folded, so that a conversation reads as questions and answers.
        <details ref={evidence} className="evidence">
          <summary>Steps and sources</summary>
          <Trace exchange={exchange} />
          {sources}
        </details>
      )}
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
  const { answer, error } = exchange;
  const question = fullQuestionOf(exchange);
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
