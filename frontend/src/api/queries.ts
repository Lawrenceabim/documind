import {
  type QueryClient,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { ApiError, api, unwrap } from "./client";
import type { components } from "./schema";

export type Organisation = components["schemas"]["Organisation"];
export type KnowledgeBase = components["schemas"]["KnowledgeBase"];
export type Document = components["schemas"]["Document"];
export type Passage = components["schemas"]["Passage"];
export type Topic = components["schemas"]["Topic"];
export type DocumentVersion = components["schemas"]["DocumentVersion"];
export type ApiKey = components["schemas"]["ApiKey"];
export type NewApiKey = components["schemas"]["NewApiKeyRequest"];
export type SearchQuality = components["schemas"]["SearchQuality"];
export type Session = components["schemas"]["Session"];
export type SearchMode = "hybrid" | "semantic" | "keyword";

/** Where a knowledge base lives. Every tenant endpoint needs both ids. */
export type KbPath = { org_id: string; kb_id: string };

// --- Session -----------------------------------------------------------------

const SESSION = ["session"];

export function useSession() {
  return useQuery({
    queryKey: SESSION,
    queryFn: () => unwrap(api.GET("/api/v1/auth/session/")),
    staleTime: Number.POSITIVE_INFINITY,
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      unwrap(api.POST("/api/v1/auth/login/", { body })),
    onSuccess: (session) => client.setQueryData(SESSION, session),
    gcTime: 0, // do not keep the password in memory
  });
}

/** Look around without an account. */
export function useDemo() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/auth/demo/")),
    onSuccess: (session) => client.setQueryData(SESSION, session),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/auth/logout/")),
    onSuccess: () => forgetUser(client),
  });
}

function forgetUser(client: QueryClient) {
  client.setQueryData<Session>(SESSION, (old) => old && { ...old, user: null });
  // The next person at this computer must not see what was loaded.
  client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== SESSION[0] });
  client.getMutationCache().clear();
}

/** Email a link for choosing a new password. */
export function useForgotPassword() {
  return useMutation({
    mutationFn: (email: string) =>
      unwrap(api.POST("/api/v1/auth/password-reset/", { body: { email } })),
  });
}

export function useNewPassword() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { token: string; password: string }) =>
      unwrap(api.POST("/api/v1/auth/password-reset/confirm/", { body })),
    // The new password signs everybody out, maybe also in this browser.
    onSuccess: () => client.invalidateQueries({ queryKey: SESSION }),
    gcTime: 0, // do not keep the password in memory
  });
}

/** Email a link for making an account. */
export function useSignUp() {
  return useMutation({
    mutationFn: (email: string) => unwrap(api.POST("/api/v1/auth/sign-up/", { body: { email } })),
  });
}

export function useConfirmSignUp() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { token: string; password: string }) =>
      unwrap(api.POST("/api/v1/auth/sign-up/confirm/", { body })),
    onSuccess: (session) => {
      // Somebody else, or the demo, may have been signed in here before.
      client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== SESSION[0] });
      client.setQueryData(SESSION, session);
    },
    gcTime: 0, // do not keep the password in memory
  });
}

export function useDeleteAccount() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.DELETE("/api/v1/auth/account/")),
    onSuccess: () => forgetUser(client),
  });
}

/** After a 401 or 403, find out whether the session has ended. The site then shows the landing page. */
export function checkSessionAfter(error: Error, client: QueryClient) {
  if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
    client.invalidateQueries({ queryKey: SESSION });
  }
}

// --- Organisations and knowledge bases ----------------------------------------

type Page<T> = { next?: string | null; results: T[] };

/** The API gives the address of the next page. Only its cursor is needed. */
function cursorOf(page: Page<unknown>): string | undefined {
  return page.next ? (new URL(page.next).searchParams.get("cursor") ?? undefined) : undefined;
}

async function allPages<T>(load: (cursor?: string) => Promise<Page<T>>): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | undefined;
  do {
    const page = await load(cursor);
    items.push(...page.results);
    cursor = cursorOf(page);
  } while (cursor);
  return items;
}

/** Show a new item at once, so that the site can open it, and then load the real list. */
function addToList<T>(client: QueryClient, queryKey: string[], created: T) {
  client.setQueryData<T[]>(queryKey, (items) => [created, ...(items ?? [])]);
  client.invalidateQueries({ queryKey });
}

export function useOrganisations() {
  return useQuery({
    queryKey: ["organisations"],
    queryFn: () =>
      allPages((cursor) =>
        unwrap(api.GET("/api/v1/organisations/", { params: { query: { cursor } } })),
      ),
  });
}

export function useCreateOrganisation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => unwrap(api.POST("/api/v1/organisations/", { body: { name } })),
    onSuccess: (created) => addToList(client, ["organisations"], created),
  });
}

export function useKnowledgeBases(org_id: string) {
  return useQuery({
    queryKey: ["knowledge-bases", org_id],
    queryFn: () =>
      allPages((cursor) =>
        unwrap(
          api.GET("/api/v1/organisations/{org_id}/knowledge-bases/", {
            params: { path: { org_id }, query: { cursor } },
          }),
        ),
      ),
  });
}

export function useCreateKnowledgeBase(org_id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; description: string }) =>
      unwrap(
        api.POST("/api/v1/organisations/{org_id}/knowledge-bases/", {
          params: { path: { org_id } },
          body,
        }),
      ),
    onSuccess: (created) => addToList(client, ["knowledge-bases", org_id], created),
  });
}

/** Change the name or the description. */
export function useUpdateKnowledgeBase(path: KbPath) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; description: string }) =>
      unwrap(
        api.PATCH("/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/", {
          params: { path },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: ["knowledge-bases", path.org_id] }),
  });
}

export function useDeleteKnowledgeBase(path: KbPath) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.DELETE("/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/", {
          params: { path },
        }),
      ),
    onSuccess: () => {
      const queryKey = ["knowledge-bases", path.org_id];
      client.setQueryData<KnowledgeBase[]>(queryKey, (items) =>
        items?.filter(({ id }) => id !== path.kb_id),
      );
      client.invalidateQueries({ queryKey });
      // The keys that only worked inside it are gone too.
      client.invalidateQueries({ queryKey: ["api-keys", path.org_id] });
    },
  });
}

// --- Documents ----------------------------------------------------------------

const DOCUMENTS = "/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/documents/";
const documentsKey = (path: KbPath) => ["documents", path.org_id, path.kb_id];

export function useDocuments(path: KbPath) {
  return useInfiniteQuery({
    queryKey: documentsKey(path),
    queryFn: ({ pageParam }) =>
      unwrap(api.GET(DOCUMENTS, { params: { path, query: { cursor: pageParam } } })),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: cursorOf,
    // Indexing runs in the background, so ask again until nothing is waiting.
    refetchInterval: ({ state }) =>
      state.data?.pages.some((page) => page.results.some((d) => d.status === "pending"))
        ? 1500
        : false,
  });
}

function fileForm(file: File) {
  return {
    // The schema can only describe a file as text.
    body: { file: file as unknown as string },
    bodySerializer: () => {
      const form = new FormData();
      form.append("file", file);
      return form;
    },
  };
}

export type Upload = { file: File; replaces?: string };

/** Add a document, or replace the contents of the one that `replaces` names. */
export function useUpload(path: KbPath) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ file, replaces }: Upload) => {
      const call = replaces
        ? api.POST(`${DOCUMENTS}{document_id}/versions/`, {
            params: { path: { ...path, document_id: replaces } },
            ...fileForm(file),
          })
        : api.POST(DOCUMENTS, { params: { path }, ...fileForm(file) });
      const document: Document = await unwrap(call);
      return { document, isNew: (await call).response.status === 201 };
    },
    onSuccess: () => client.invalidateQueries({ queryKey: documentsKey(path) }),
  });
}

export function useDeleteDocument(path: KbPath) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (document_id: string) =>
      unwrap(
        api.DELETE(`${DOCUMENTS}{document_id}/`, { params: { path: { ...path, document_id } } }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: documentsKey(path) }),
  });
}

/** Every upload of one document, newest first. `latest` makes a new upload load the list again. */
export function useVersions(path: KbPath, document_id: string, latest: string) {
  return useQuery({
    queryKey: ["versions", document_id, latest],
    queryFn: () =>
      allPages((cursor) =>
        unwrap(
          api.GET(`${DOCUMENTS}{document_id}/versions/`, {
            params: { path: { ...path, document_id }, query: { cursor } },
          }),
        ),
      ),
  });
}

// --- Search -------------------------------------------------------------------

export function useSearch(path: KbPath, q: string, mode: SearchMode) {
  return useQuery({
    queryKey: ["search", path.org_id, path.kb_id, q, mode],
    queryFn: () => runSearch(path, { q, mode }),
    enabled: q !== "",
  });
}

export async function runSearch(
  path: KbPath,
  query: { q: string; mode: SearchMode; limit?: number },
): Promise<{ results: Passage[]; milliseconds: number }> {
  const start = performance.now();
  const { results } = await unwrap(
    api.GET("/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/search/", {
      params: { path, query },
    }),
  );
  return { results, milliseconds: performance.now() - start };
}

/** Headings from the documents, to suggest a first question. */
export function useTopics(path: KbPath) {
  return useQuery({
    queryKey: ["topics", path.org_id, path.kb_id],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/organisations/{org_id}/knowledge-bases/{kb_id}/topics/", {
          params: { path },
        }),
      ),
  });
}

export function useSearchQuality() {
  return useQuery({
    queryKey: ["search-quality"],
    queryFn: () => unwrap(api.GET("/api/v1/search-quality/")),
    staleTime: Number.POSITIVE_INFINITY,
  });
}

export function useLanguageModel() {
  return useQuery({
    queryKey: ["language-model"],
    queryFn: () => unwrap(api.GET("/api/v1/language-model/")),
    // Often while it starts, rarely once it runs.
    refetchInterval: ({ state }) => (state.data?.ready ? 60_000 : 5_000),
  });
}

// --- API keys and usage -------------------------------------------------------

const API_KEYS = "/api/v1/organisations/{org_id}/api-keys/";

export function useUsage(org_id: string) {
  return useQuery({
    queryKey: ["usage", org_id],
    queryFn: () =>
      unwrap(api.GET("/api/v1/organisations/{org_id}/usage/", { params: { path: { org_id } } })),
    staleTime: 0,
  });
}

export function useApiKeys(org_id: string) {
  return useQuery({
    queryKey: ["api-keys", org_id],
    queryFn: () =>
      allPages((cursor) =>
        unwrap(api.GET(API_KEYS, { params: { path: { org_id }, query: { cursor } } })),
      ),
  });
}

export function useCreateApiKey(org_id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: NewApiKey) =>
      unwrap(api.POST(API_KEYS, { params: { path: { org_id } }, body })),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api-keys", org_id] }),
    gcTime: 0, // do not keep the secret in memory
  });
}

export function useRevokeApiKey(org_id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (key_id: string) =>
      unwrap(api.DELETE(`${API_KEYS}{key_id}/`, { params: { path: { org_id, key_id } } })),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api-keys", org_id] }),
  });
}
