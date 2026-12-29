import { type ReactNode, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useDemo, useSearchQuality, useSession } from "../api/queries";
import { Copyright, REPOSITORY } from "../components/Copyright";
import { LookSettings } from "../components/LookSettings";
import { Scene } from "../components/Scene";
import { TracePlan } from "../components/Trace";
import { Loading, Problem } from "../components/ui";
import { EXAMPLES, type Example } from "../lib/example";
import { useTitle } from "../lib/title";
import { SCAN_SECONDS } from "../scene/math";
import { Differences, Kinds } from "./QualityPage";

/** What a visitor sees first. */
export function LandingPage() {
  const [example, setExample] = useState<Example>(EXAMPLES[0]);
  const session = useSession().data;
  const isSignedIn = Boolean(session?.user);
  const hasDemo = !isSignedIn && session?.demo_available;
  const { state } = useLocation();
  useTitle();
  return (
    <div className="landing">
      <div className="hero">
        <Scene kind="laser" frame="hero" story={example.story} />
        <header className="landing-head">
          <span className="logo">
            <img src="/icon.svg" alt="" width="30" height="30" />
            DocuMind
          </span>
          <LookSettings />
          <a href={REPOSITORY}>Source code</a>
          {isSignedIn ? (
            <Link to="/" className="button">
              Open DocuMind
            </Link>
          ) : (
            <Link to="/login" state={state} className={hasDemo ? undefined : "button"}>
              Sign in
            </Link>
          )}
        </header>
        <div className="hero-main">
          <h1>Answers you can check, word for word</h1>
          <p>
            DocuMind answers questions about your documents and shows the exact quote behind every
            sentence. If the documents do not say, it says “I don't know”.
          </p>
          {hasDemo && <TryDemo />}
          <fieldset className="example-questions">
            <legend>Try it with two EU laws, the GDPR and the NIS2 Directive:</legend>
            {EXAMPLES.map((other) => (
              <button
                key={other.question}
                type="button"
                aria-pressed={other === example}
                onClick={() => setExample(other)}
              >
                {other.question}
              </button>
            ))}
          </fieldset>
          <Reply key={example.question} example={example} />
        </div>
      </div>
      <main>
        <Part
          title="Search finds the eight passages that fit"
          text="DocuMind searches by meaning and by exact words at the same time, and merges the two lists. The language model reads only the best eight passages, not the whole document. The ring around the brain shows the words of your question, written in their own ASCII code."
          scene={<Scene kind="mind" story={example.search} />}
        />
        <Part
          title="Code checks every quote"
          text="A language model can make things up. So DocuMind has it copy the words that prove each sentence, and ordinary code looks for those words in the document. An answer that fails the check is never shown. Move the lens to read the page yourself."
          scene={<Scene kind="scanner" story={EXAMPLES[1].story} />}
        >
          <TracePlan />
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
              Everything can run on one computer with Docker, the language model too, so that
              documents stay there. The{" "}
              <a href={`${REPOSITORY}/tree/main/docs/adr`}>decision records</a> say why each part
              was chosen.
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
      <footer>
        <Copyright />
        <p className="copyright">
          Law texts: © European Union, <a href="https://eur-lex.europa.eu">EUR-Lex</a>
        </p>
        <a href={REPOSITORY}>Source code</a>
      </footer>
    </div>
  );
}

function TryDemo() {
  const demo = useDemo();
  const navigate = useNavigate();
  return (
    <div className="try-demo">
      <button
        type="button"
        disabled={demo.isPending}
        onClick={() => demo.mutate(undefined, { onSuccess: () => navigate("/") })}
      >
        {demo.isPending ? "Opening the demo" : "Try the demo"}
      </button>
      <span>No account needed</span>
      <Problem error={demo.error} />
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
  ["Answers", "Qwen 3.5 4B with llama.cpp, or a hosted model"],
  ["Background jobs", "Celery and Redis"],
  ["Website", "React and TypeScript, on the same public API"],
] as const;

type PartProps = { title: string; text: ReactNode; scene?: ReactNode; children?: ReactNode };

function Part({ title, text, scene, children }: PartProps) {
  if (scene) {
    return (
      <section className="part with-scene">
        <div>
          <h2>{title}</h2>
          <p>{text}</p>
          {children}
        </div>
        {scene}
      </section>
    );
  }
  return (
    <section className="part">
      <div>
        <h2>{title}</h2>
        <p>{text}</p>
      </div>
      <div>{children}</div>
    </section>
  );
}

const SCAN = SCAN_SECONDS * 1000;

/** The answer appears when the laser has read the pages. */
function Reply({ example }: { example: Example }) {
  const [isRead, setRead] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setRead(true), SCAN);
    return () => clearTimeout(timer);
  }, []);
  return (
    <div className="example" aria-live="polite">
      <p className="answer">{isRead ? example.answer : "Reading the pages"}</p>
      {isRead && <p>{example.from}</p>}
    </div>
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
