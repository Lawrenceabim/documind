import { type ReactNode, useRef, useState } from "react";
import { Link } from "react-router";
import { useSearchQuality } from "../api/queries";
import { Bits } from "../components/Bits";
import { LookSettings } from "../components/LookSettings";
import { TracePlan } from "../components/Trace";
import { Loading, Marked, Section } from "../components/ui";
import { markQuote } from "../lib/text";
import { useTitle } from "../lib/title";
import { Differences, Kinds } from "./QualityPage";

const REPOSITORY = "https://github.com/Lawrenceabim/documind";

/** What a visitor sees first. */
export function LandingPage() {
  const intro = useRef<HTMLDivElement>(null);
  useTitle();
  return (
    <div className="landing">
      <div className="hero">
        <Bits under={intro} />
        <div ref={intro}>
          <header className="landing-head">
            <span className="logo">
              <img src="/icon.svg" alt="" width="28" height="28" />
              DocuMind
            </span>
            <LookSettings />
            <a href={REPOSITORY}>Source code</a>
            <Link to="/login">Sign in</Link>
          </header>
          <div className="hero-main">
            <div>
              <h1>Answers you can check, word for word</h1>
              <p>
                DocuMind answers questions about your documents and shows the exact quote behind
                every sentence. If the documents do not say, it says “I don't know”.
              </p>
              <div className="hero-actions">
                <Link to="/login" className="button">
                  Sign in
                </Link>
                <a href="#how">See how it works</a>
              </div>
            </div>
            <Example />
          </div>
        </div>
        <p className="hero-note">These 0s and 1s are the ASCII code of the date they write.</p>
      </div>
      <main>
        <Part
          id="how"
          title="Code checks every quote"
          text="A language model can make things up. So DocuMind has it copy the words that prove each sentence, and ordinary code looks for those words in the document. An answer that fails the check is never shown."
        >
          <div className="panel">
            <TracePlan />
          </div>
        </Part>
        <Quality />
        <Part
          title="The database keeps organisations apart"
          text="Every document belongs to one organisation, and Postgres itself decides which rows a request may see. If the code ever forgets to filter, the documents of other organisations still stay hidden."
        >
          <pre>{POLICY}</pre>
        </Part>
        <Part
          title="How it is built"
          text={
            <>
              Everything runs on one computer with Docker, the language model too, so documents stay
              there. The <a href={`${REPOSITORY}/tree/main/docs/adr`}>decision records</a> say why
              each part was chosen.
            </>
          }
        >
          <dl className="built">
            {BUILT.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </Part>
      </main>
    </div>
  );
}

// From backend/apps/tenancy/rls.py.
const POLICY = `ALTER TABLE knowledge_chunk ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON knowledge_chunk
  USING (organisation_id =
    NULLIF(current_setting('app.current_org_id', true), '')::uuid)
  WITH CHECK (organisation_id =
    NULLIF(current_setting('app.current_org_id', true), '')::uuid);`;

const BUILT = [
  ["API", "Django and Django REST Framework"],
  ["Data", "Postgres for rows, full-text search and vectors (pgvector)"],
  ["Search", "By meaning and by words, merged by rank"],
  ["Answers", "Qwen 3.5 4B with llama.cpp"],
  ["Background jobs", "Celery and Redis"],
  ["Website", "React and TypeScript, on the same public API"],
] as const;

type PartProps = { id?: string; title: string; text: ReactNode; children: ReactNode };

function Part({ id, title, text, children }: PartProps) {
  return (
    <section className="part" id={id}>
      <div>
        <h2>{title}</h2>
        <p>{text}</p>
      </div>
      <div>{children}</div>
    </section>
  );
}

function Quality() {
  const quality = useSearchQuality();
  if (quality.isPending) return <Loading />;
  if (quality.isError) return null; // the rest of the page does not need it
  const { configs, questions, documents } = quality.data;
  const recall = configs.find((config) => config.is_default)?.metrics["recall@10"] ?? 0;
  return (
    <section className="part wide">
      <div>
        <h2>Search quality is measured</h2>
        <p>
          {questions.length} test questions about {documents.length} public documents, such as the
          GDPR, run against {configs.length} ways to search. The one in use puts{" "}
          <strong>{Math.round(recall * 100)}%</strong> of what a question needs in its first 10
          results. The charts also show where it fails, and which differences could be chance. An AI
          wrote the questions, and nobody has checked them yet.
        </p>
      </div>
      <div className="side-by-side">
        <Differences configs={configs} />
        <Kinds configs={configs} questions={questions} />
      </div>
    </section>
  );
}

const PASSAGE =
  "The company pays up to 140 euros a night for a hotel, breakfast included. In London, Paris and Zurich the limit is 190 euros.";

/** Two made-up exchanges: one that the document answers, and one that it does not. */
function Example() {
  const [known, setKnown] = useState(true);
  return (
    <Section
      title="Try the difference"
      note="An example with the travel policy of a made-up company."
    >
      <div className="example-questions">
        <button type="button" aria-pressed={known} onClick={() => setKnown(true)}>
          What is the hotel limit in Zurich?
        </button>
        <button type="button" aria-pressed={!known} onClick={() => setKnown(false)}>
          Can I bring my dog?
        </button>
      </div>
      <div className="example" aria-live="polite">
        {known ? (
          <>
            <p className="answer">
              The limit in Zurich is 190 euros a night. <span className="cite">1</span>
            </p>
            <div className="example-source">
              <p className="source-head">
                <span className="cite">1</span>
                <strong>travel-policy.pdf</strong>
                <span className="place">Page 2, Hotels</span>
              </p>
              <p className="passage">
                <Marked
                  pieces={markQuote(PASSAGE, "In London, Paris and Zurich the limit is 190 euros.")}
                />
              </p>
            </div>
          </>
        ) : (
          <>
            <p className="answer">I don't know. I could not find the answer in these documents.</p>
            <p className="example-reason">
              The policy says nothing about dogs, so there is no quote to show and no answer to
              invent.
            </p>
          </>
        )}
      </div>
    </Section>
  );
}
