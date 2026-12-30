import { type CSSProperties, Fragment, useState } from "react";
import { type SearchQuality, useSearchQuality } from "../api/queries";
import { Loading, Problem, Section } from "../components/ui";
import { formatDate } from "../lib/text";
import { useTitle } from "../lib/title";

type Config = SearchQuality["configs"][number];
type Question = SearchQuality["questions"][number];

const METRICS = [
  { key: "ndcg@10", label: "nDCG@10", help: "How close is the order to the best possible one?" },
  { key: "mrr@10", label: "MRR@10", help: "How far down is the first useful result?" },
  { key: "recall@5", label: "Recall@5", help: "How much of what is needed is in the top 5?" },
  { key: "recall@10", label: "Recall@10", help: "How much of what is needed is in the top 10?" },
  { key: "precision@5", label: "Precision@5", help: "How much of the top 5 is useful?" },
] as const;

const KINDS: Record<string, string> = {
  exact: "names an article or identifier",
  direct: "uses the document's own words",
  everyday: "uses other words than the document",
  short: "is a single word",
};

const CHUNKERS: Record<string, string> = { paragraph: "Paragraphs", window: "Fixed windows" };

const configLabel = (config: Config) =>
  `${CHUNKERS[config.chunker] ?? config.chunker}, ${config.mode}`;
const share = (value: number) => ({ "--share": value }) as CSSProperties;
const signed = (value: number) => (value < 0 ? "−" : "+") + Math.abs(value).toFixed(3);

export function QualityPage() {
  const quality = useSearchQuality();
  useTitle("Search quality");
  if (quality.isPending) return <Loading />;
  if (quality.isError) return <Problem error={quality.error} />;
  const { configs, questions, documents, embedding_model, measured_at } = quality.data;
  return (
    <>
      <header className="page-head">
        <h1>Search quality</h1>
        <p>
          {questions.length} test questions about {documents.length} public documents (GDPR, NIS2
          and two NIST guides), measured on {formatDate(measured_at)} with{" "}
          <code>{embedding_model}</code>. Your own documents are not part of this.
        </p>
        <p>
          So few questions can show large differences, not small ones, so treat small gaps with
          care.
        </p>
      </header>
      <Scores configs={configs} />
      <div className="side-by-side">
        <Differences configs={configs} />
        <Kinds configs={configs} questions={questions} />
      </div>
      <Questions configs={configs} questions={questions} />
    </>
  );
}

function ConfigName({ config }: { config: Config }) {
  return (
    <>
      {configLabel(config)}
      {config.is_default && <span className="tag">in use</span>}
    </>
  );
}

function Scores({ configs }: { configs: Config[] }) {
  return (
    <Section title="Every configuration" note="Higher is better, and 1 is perfect. Best in bold.">
      <div className="table-wrap">
        <table className="scores">
          <thead>
            <tr>
              <th>Text split by, search by</th>
              {METRICS.map(({ key, label, help }) => (
                <th key={key} className="number" title={help}>
                  {label}
                </th>
              ))}
              <th className="number">Passages</th>
              <th className="number" title="Median time of one search">
                Time
              </th>
            </tr>
          </thead>
          <tbody>
            {configs.map((config) => (
              <tr key={config.name} className={config.is_default ? "default" : undefined}>
                <th scope="row">
                  <ConfigName config={config} />
                </th>
                {METRICS.map(({ key }) => {
                  const value = config.metrics[key] ?? 0;
                  const best = value === Math.max(...configs.map((c) => c.metrics[key] ?? 0));
                  return (
                    <td key={key} className={best ? "number bar best" : "number bar"}>
                      <span style={share(value)}>{value.toFixed(3)}</span>
                    </td>
                  );
                })}
                <td className="number">{config.chunk_count.toLocaleString()}</td>
                <td className="number">{config.median_latency_ms.toFixed(0)} ms</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

export function Differences({ configs }: { configs: Config[] }) {
  const base = configs.find((config) => config.is_default);
  // 0 is in the middle, and the longest line just fits.
  const ends = configs.flatMap(({ difference: d }) => (d ? [d.low, d.high] : []));
  const range = Math.max(...ends.map(Math.abs));
  const place = (value: number) => `${(50 + (50 * value) / range).toFixed(2)}%`;
  return (
    <Section
      title="Is the difference real?"
      note={`nDCG@10 compared with the one in use${base ? ` (${configLabel(base).toLowerCase()})` : ""}. The line is the 95% interval. If it crosses 0, other questions could reverse the result.`}
    >
      <ul className="intervals">
        {configs.map((config) => {
          const { name, difference } = config;
          if (!difference) return null;
          const { mean, low, high } = difference;
          const proven = low > 0 || high < 0;
          return (
            <li key={name}>
              <span>{configLabel(config)}</span>
              <span
                className="interval"
                role="img"
                aria-label={`${signed(low)} to ${signed(high)}`}
                title={`${signed(mean)}, 95% interval ${signed(low)} to ${signed(high)}`}
              >
                <i className="zero" />
                <i
                  className="range"
                  style={{ left: place(low), right: `${100 - Number.parseFloat(place(high))}%` }}
                />
                <i className="dot" style={{ left: place(mean) }} />
              </span>
              <code>{signed(mean)}</code>
              <span className={proven ? "verdict proven" : "verdict"}>
                {proven ? (mean > 0 ? "Better" : "Worse") : "Not proven"}
              </span>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

export function Kinds({ configs, questions }: { configs: Config[]; questions: Question[] }) {
  const kinds = Object.keys(configs[0]?.ndcg_by_kind ?? {});
  return (
    <Section
      title="Where search struggles"
      note="nDCG@10 by kind of question. Stronger colour is better."
    >
      <div className="table-wrap">
        <table className="heat">
          <thead>
            <tr>
              <th aria-label="Configuration" />
              {kinds.map((kind) => (
                <th key={kind} className="number" title={`The question ${KINDS[kind] ?? ""}`}>
                  {kind} ({questions.filter((question) => question.kind === kind).length})
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {configs.map((config) => (
              <tr key={config.name}>
                <th scope="row">
                  <ConfigName config={config} />
                </th>
                {kinds.map((kind) => {
                  const value = config.ndcg_by_kind[kind] ?? 0;
                  return (
                    <td
                      key={kind}
                      className="number"
                      style={share(value)}
                      title={`${configLabel(config)}, ${kind}: ${value.toFixed(3)}`}
                    >
                      {value.toFixed(2)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

function Questions({ configs, questions }: { configs: Config[]; questions: Question[] }) {
  const [kind, setKind] = useState("");
  const [missedOnly, setMissedOnly] = useState(false);
  const [open, setOpen] = useState<string>();
  const used = configs.findIndex((config) => config.is_default);
  const shown = questions.filter(
    (question) =>
      (!kind || question.kind === kind) && (!missedOnly || question.first_hit[used] === null),
  );
  return (
    <Section
      title="Question by question"
      note="The rank of the first useful passage. A dash means it was not in the top 10."
    >
      <div className="filters">
        <label>
          Kind
          <select value={kind} onChange={({ target }) => setKind(target.value)}>
            <option value="">All</option>
            {Object.entries(KINDS).map(([value, meaning]) => (
              <option key={value} value={value}>
                {value}: {meaning}
              </option>
            ))}
          </select>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={missedOnly}
            onChange={({ target }) => setMissedOnly(target.checked)}
          />
          Only those the search in use misses
        </label>
        <span>
          {shown.length} of {questions.length}
        </span>
      </div>
      <div className="table-wrap">
        <table className="questions">
          <thead>
            <tr>
              <th>Question</th>
              <th>Kind</th>
              {configs.map((config) => (
                <th key={config.name} className="number">
                  {CHUNKERS[config.chunker] ?? config.chunker}
                  <br />
                  {config.mode}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((question) => (
              <Fragment key={question.id}>
                <tr>
                  <td>
                    <button
                      type="button"
                      className="row-button"
                      aria-expanded={open === question.id}
                      onClick={() => setOpen(open === question.id ? undefined : question.id)}
                    >
                      {question.question}
                    </button>
                  </td>
                  <td>{question.kind}</td>
                  {question.first_hit.map((rank, index) => (
                    <td
                      key={configs[index]?.name}
                      className={rank === null ? "number missed" : "number"}
                      title={`nDCG@10 ${question.ndcg[index]?.toFixed(3)}`}
                    >
                      {rank ?? "–"}
                    </td>
                  ))}
                </tr>
                {open === question.id && (
                  <tr className="versions">
                    <td colSpan={2 + configs.length}>
                      <p>{question.answer}</p>
                      <p>
                        Found in{" "}
                        {question.sources
                          .map(({ document, page }) => document + (page ? `, page ${page}` : ""))
                          .join("; ")}
                      </p>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
