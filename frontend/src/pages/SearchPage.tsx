import { useOutletContext, useSearchParams } from "react-router";
import { type SearchMode, useDocuments, useSearch } from "../api/queries";
import { NoDocuments } from "../components/NoDocuments";
import type { Place } from "../components/Shell";
import { Source } from "../components/Source";
import { Empty, Loading, Problem } from "../components/ui";
import { countPassages, formatDuration, markWords } from "../lib/text";

const MODES: { value: SearchMode; label: string }[] = [
  { value: "hybrid", label: "Meaning and words" },
  { value: "semantic", label: "Meaning only" },
  { value: "keyword", label: "Exact words only" },
];

export function SearchPage() {
  const { path } = useOutletContext<Place>();
  // The search is in the address, so Back works and a result can be bookmarked.
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const mode = MODES.find(({ value }) => value === params.get("mode"))?.value ?? "hybrid";
  const search = useSearch(path, q, mode);
  const documents = useDocuments(path);

  if (documents.data?.pages[0]?.results.length === 0) return <NoDocuments />;

  return (
    <section>
      <search>
        <form
          key={q}
          className="question"
          onSubmit={(event) => {
            event.preventDefault();
            const words = String(new FormData(event.currentTarget).get("q")).trim();
            if (words) setParams({ q: words, mode });
          }}
        >
          <label htmlFor="q">Find passages in these documents</label>
          <div className="field-row">
            <input id="q" name="q" type="search" required maxLength={1000} defaultValue={q} />
            <button type="submit">Search</button>
          </div>
        </form>
        <fieldset className="modes">
          <legend>Match by</legend>
          {MODES.map(({ value, label }) => (
            <label key={value}>
              <input
                type="radio"
                name="mode"
                checked={mode === value}
                onChange={() => setParams(q ? { q, mode: value } : { mode: value })}
              />
              {label}
            </label>
          ))}
        </fieldset>
      </search>
      {search.data && search.data.results.length > 0 && (
        <p className="summary">
          {countPassages(search.data.results.length)} in {formatDuration(search.data.milliseconds)},
          best first.
          {mode === "hybrid" && " The numbers say where each kind of search ranked a passage."}
        </p>
      )}
      {search.isLoading && <Loading>Searching</Loading>}
      <Problem error={search.error} />
      {search.data?.results.length === 0 && (
        <Empty title="Nothing found">
          <p>
            {mode === "keyword"
              ? "No passage has these exact words. Matching by meaning may find it."
              : "Check on the Documents page that your documents are ready."}
          </p>
        </Empty>
      )}
      <ol className="results">
        {search.data?.results.map((passage, index) => (
          <li key={passage.chunk_id}>
            <Source
              passage={passage}
              pieces={markWords(passage.text, q)}
              badge={<span className="rank">{index + 1}</span>}
            />
          </li>
        ))}
      </ol>
    </section>
  );
}
