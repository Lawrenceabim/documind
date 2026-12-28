import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api, unwrap } from "./client";
import type { KbPath, Passage } from "./queries";

// Written by hand until the answers endpoint is on main. Then they come from schema.d.ts.
export type Citation = { number: number; quote: string; passage: Passage };
export type Answer = {
  answered: boolean;
  answer: string;
  citations: Citation[];
  no_answer_reason: string | null;
  model: string;
};

/** A question asked since the page was loaded. The API does not store them. */
export type Exchange = {
  id: number;
  question: string;
  askedAt: number;
  answer?: Answer;
  error?: string;
};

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
    mutationFn: ({ question }: Exchange) => requestAnswer(path, question),
    onMutate: (exchange) => change((exchanges) => [exchange, ...exchanges]),
    onSuccess: (answer, { id }) => finish(id, { answer }),
    onError: (error, { id }) => finish(id, { error: error.message }),
  });

  return {
    exchanges: data,
    ask: (question: string) => ask.mutate({ id: nextId++, question, askedAt: Date.now() }),
  };
}

type AnswerCall = (
  path: string,
  init: object,
) => Promise<{ data?: Answer; error?: unknown; response: Response }>;

async function requestAnswer(path: KbPath, question: string): Promise<Answer> {
  try {
    return await unwrap(
      (api.POST as unknown as AnswerCall)(
        "/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/answers/",
        { params: { path }, body: { question } },
      ),
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      throw new ApiError("This version of DocuMind cannot answer questions yet.", 404);
    }
    throw error;
  }
}
