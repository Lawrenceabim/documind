import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "./client";
import { type KbPath, type Passage, runSearch } from "./queries";
import type { components } from "./schema";

export type Answer = components["schemas"]["Answer"];
/** A language that the API can answer in. */
export type AnswerLanguage = NonNullable<components["schemas"]["QuestionRequest"]["language"]>;
export type Citation = components["schemas"]["Citation"];

/** A question asked since the page was loaded. The API does not store them. */
export type Exchange = {
  id: number;
  question: string;
  /** The language that was chosen for the answer. Without it, that of the question. */
  language?: AnswerLanguage;
  askedAt: number;
  finishedAt?: number;
  /** What the model gets to read. Search takes milliseconds, so this is there long before the answer. */
  passages?: Passage[];
  searchMs?: number;
  answer?: Answer;
  error?: string;
};

// The API gives the model the same number of passages from the same search.
const PASSAGES = 8;

let nextId = 1;

/** Questions live next to the server data, so an answer still arrives after changing tab. */
export function useExchanges(path: KbPath) {
  const client = useQueryClient();
  const key = ["exchanges", path.org_id, path.kb_id];
  const { data } = useQuery<Exchange[]>({
    queryKey: key,
    queryFn: () => client.getQueryData<Exchange[]>(key) ?? [],
    initialData: [],
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: Number.POSITIVE_INFINITY,
  });
  const change = (update: (exchanges: Exchange[]) => Exchange[]) =>
    client.setQueryData<Exchange[]>(key, (exchanges) => update(exchanges ?? []));
  const finish = (id: number, result: Partial<Exchange>) =>
    change((exchanges) => exchanges.map((e) => (e.id === id ? { ...e, ...result } : e)));

  const ask = useMutation({
    mutationFn: ({ question, language }: Exchange) => requestAnswer(path, question, language),
    onMutate: (exchange) => {
      change((exchanges) => [exchange, ...exchanges]);
      runSearch(path, { q: exchange.question, mode: "hybrid", limit: PASSAGES })
        .then(({ results, milliseconds }) =>
          finish(exchange.id, { passages: results, searchMs: milliseconds }),
        )
        .catch(() => {}); // only extra information, and the answer reports its own problems
    },
    onSuccess: (answer, { id }) => finish(id, { answer, finishedAt: Date.now() }),
    onError: (error, { id }) => {
      finish(id, { error: error.message, finishedAt: Date.now() });
      client.invalidateQueries({ queryKey: ["language-model"] });
    },
  });

  return {
    exchanges: data,
    ask: (question: string, language?: AnswerLanguage) =>
      ask.mutate({ id: nextId++, question, language, askedAt: Date.now() }),
  };
}

async function requestAnswer(
  path: KbPath,
  question: string,
  language?: AnswerLanguage,
): Promise<Answer> {
  return unwrap(
    api.POST("/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/answers/", {
      params: { path },
      body: { question, language },
    }),
  );
}
