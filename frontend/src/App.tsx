import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  BrowserRouter,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
  useOutletContext,
} from "react-router";
import { ApiError } from "./api/client";
import { checkSessionAfter, useDocuments, useSession } from "./api/queries";
import { Forward } from "./components/Forward";
import { KnowledgeBaseFrame, type Place, Shell } from "./components/Shell";
import { Loading, Problem } from "./components/ui";
import { ApiPage } from "./pages/ApiPage";
import { AskPage } from "./pages/AskPage";
import { ConfirmPage } from "./pages/ConfirmPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { NewPasswordPage } from "./pages/NewPasswordPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { QualityPage } from "./pages/QualityPage";
import { SearchPage } from "./pages/SearchPage";
import { SignUpPage } from "./pages/SignUpPage";

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError: (error) => checkSessionAfter(error, client) }),
    mutationCache: new MutationCache({ onError: (error) => checkSessionAfter(error, client) }),
    defaultOptions: {
      queries: {
        // Asking again helps when the server is restarting, not when it said no.
        retry: (failures, error) =>
          failures < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
  return client;
}

function RequireSession() {
  const session = useSession();
  const { pathname, search } = useLocation();
  if (session.isPending) return <Loading />;
  if (session.data?.user) return <Outlet />;
  if (session.isError) return <Problem error={session.error} />;
  if (pathname === "/") return <LandingPage />;
  // Visitors first see what this is. Signing in then leads to the address they opened.
  return <Navigate to="/" replace state={{ from: pathname + search }} />;
}

/** A knowledge base opens on Ask, or on Documents while there is nothing to ask about. */
function FirstPage() {
  const documents = useDocuments(useOutletContext<Place>().path);
  if (documents.isPending) return <Loading />;
  const isEmpty = documents.data?.pages[0]?.results.length === 0;
  return <Forward to={isEmpty ? "documents" : "ask"} />;
}

export function App({ client }: { client: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<NewPasswordPage />} />
          <Route path="/sign-up" element={<SignUpPage />} />
          <Route path="/confirm" element={<ConfirmPage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/about" element={<LandingPage />} />
          <Route element={<RequireSession />}>
            <Route path="/:orgId?" element={<Shell />}>
              <Route path="quality" element={<QualityPage />} />
              <Route path="api" element={<ApiPage />} />
              <Route path=":kbId?" element={<KnowledgeBaseFrame />}>
                <Route index element={<FirstPage />} />
                <Route path="ask" element={<AskPage />} />
                <Route path="search" element={<SearchPage />} />
                <Route path="documents" element={<DocumentsPage />} />
                <Route path="*" element={<Navigate to="ask" replace />} />
              </Route>
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
