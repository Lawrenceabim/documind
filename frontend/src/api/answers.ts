import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "./client";
import { type KbPath, type Passage, runSearch } from "./queries";
import type { components } from "./schema";

export type Answer = components["schemas"]["Answer"];
/** A language that the API can answer in. */
export type AnswerLanguage = NonNullable<components["schemas"]["QuestionRequest"]["language"]>;
export type Citation = components["schemas"]["Citation"];
type EarlierTurn = components["schemas"]["EarlierTurnRequest"];

/** A question asked since the page was loaded. The API does not store them. */
export type Exchange = {
  id: number;
  question: string;
  /** What the API gets to understand a follow-up. Empty for the first question. */
  earlier: EarlierTurn[];
  /** The language that was chosen for the answer. Without it, that of the question. */
  language?: AnswerLanguage;
  askedAt: number;
  finishedAt?: number;
  /**
   * What the model gets to read. Search takes milliseconds, so this is there long before the
   * answer. For a follow-up it comes after, because only the API knows the full question.
   */
  passages?: Passage[];
  searchMs?: number;
  answer?: Answer;
  error?: string;
};

// The API gives the model the same number of passages from the same search.
const PASSAGES = 8;

// The API accepts no more than this.
const MAX_EARLIER = 3;

let nextId = 1;

/** The question as it was searched: the full version of a follow-up, once that is known. */
export const fullQuestionOf = ({ question, answer }: Exchange) => answer?.question ?? question;

/** The end of a conversation, as the API needs it to understand the next question. */
export function earlierTurns(exchanges: Exchange[]): EarlierTurn[] {
  return exchanges.slice(-MAX_EARLIER).map((exchange) => ({
    question: fullQuestionOf(exchange),
    answer: exchange.answer?.answered ? exchange.answer.answer : "",
  }));
}

/** The conversation, oldest first. Questions live next to the server data, so an answer still arrives after changing tab. */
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

  const showPassages = (id: number, question: string) =>
    runSearch(path, { q: question, mode: "hybrid", limit: PASSAGES })
      .then(({ results, milliseconds }) =>
        finish(id, { passages: results, searchMs: milliseconds }),
      )
      .catch(() => {}); // only extra information, and the answer reports its own problems

  const ask = useMutation({
    mutationFn: (exchange: Exchange) => requestAnswer(path, exchange),
    onMutate: (exchange) => {
      change((exchanges) => [...exchanges, exchange]);
      if (exchange.earlier.length === 0) showPassages(exchange.id, exchange.question);
    },
    onSuccess: (answer, { id, question, earlier }) => {
      finish(id, { answer, finishedAt: Date.now() });
      if (earlier.length > 0) showPassages(id, answer.question ?? question);
    },
    onError: (error, { id }) => {
      finish(id, { error: error.message, finishedAt: Date.now() });
      client.invalidateQueries({ queryKey: ["language-model"] });
    },
  });

  return {
    exchanges: data,
    ask: (question: string, language?: AnswerLanguage) =>
      ask.mutate({
        id: nextId++,
        question,
        earlier: earlierTurns(data),
        language,
        askedAt: Date.now(),
      }),
    /** Forget everything. An answer that is still on its way is dropped when it arrives. */
    startAgain: () => change(() => []),
  };
}

async function requestAnswer(
  path: KbPath,
  { question, earlier, language }: Exchange,
): Promise<Answer> {
  return unwrap(
    api.POST("/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/answers/", {
      params: { path },
      body: { question, language, ...(earlier.length > 0 && { earlier }) },
    }),
  );
}
