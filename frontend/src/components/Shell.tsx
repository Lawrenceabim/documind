import { useState } from "react";
import { Navigate, NavLink, Outlet, useNavigate, useOutletContext, useParams } from "react-router";
import {
  type KnowledgeBase,
  type Organisation,
  useCreateKnowledgeBase,
  useCreateOrganisation,
  useKnowledgeBases,
  useLanguageModel,
  useLogout,
  useOrganisations,
  useSession,
} from "../api/queries";
import { NameForm } from "./NameForm";
import { Empty, Loading, Problem, Status } from "./ui";

const LAST_PLACE = "documind.last-place";

/** What the pages get from the frame around them. */
export type OrganisationPlace = { organisation: Organisation };
export type Place = { path: { org_id: string; kb_id: string }; canEdit: boolean };

/** The frame of the site. It chooses the organisation from the address. */
export function Shell() {
  const session = useSession();
  const organisations = useOrganisations();
  const { orgId } = useParams();

  if (organisations.isPending) return <Loading />;
  if (organisations.isError) return <Problem error={organisations.error} />;

  const organisation = organisations.data.find((o) => o.id === orgId);
  if (organisations.data.length === 0) return <FirstOrganisation />;
  if (!orgId) return <Navigate to={lastPlace(organisations.data)} replace />;

  return (
    <div className="shell">
      <aside>
        <NavLink to="/" className="logo">
          <img src="/icon.svg" alt="" width="28" height="28" />
          DocuMind
        </NavLink>
        <OrganisationPicker organisations={organisations.data} current={organisation} />
        {organisation && (
          <>
            <KnowledgeBaseList organisation={organisation} />
            <nav aria-label="Organisation">
              <h2>System</h2>
              <ul>
                <li>
                  <NavLink to={`/${organisation.id}/quality`}>Search quality</NavLink>
                </li>
                <li>
                  <NavLink to={`/${organisation.id}/api`}>API keys and usage</NavLink>
                </li>
              </ul>
            </nav>
            <ModelStatus />
          </>
        )}
        <Account email={session.data?.user?.email ?? ""} />
      </aside>
      <main>
        {organisation ? (
          <Outlet key={organisation.id} context={{ organisation } satisfies OrganisationPlace} />
        ) : (
          <NotHere what="organisation" />
        )}
      </main>
    </div>
  );
}

function ModelStatus() {
  const { data } = useLanguageModel();
  if (!data) return null;
  return (
    <p className="model">
      <code>{data.name}</code>
      <Status tone={data.ready ? "ok" : "wait"}>{data.ready ? "Ready" : "Not ready"}</Status>
    </p>
  );
}

function lastPlace(organisations: Organisation[]): string {
  const saved = localStorage.getItem(LAST_PLACE) ?? "";
  const known = organisations.some((o) => saved.startsWith(`/${o.id}`));
  return known ? saved : `/${organisations[0]?.id}`;
}

function FirstOrganisation() {
  const navigate = useNavigate();
  return (
    <main className="alone">
      <Empty title="Name your organisation">
        <p>It keeps your documents apart from everyone else's. A team or company name works.</p>
        <NameForm
          label="Organisation name"
          button="Create"
          create={useCreateOrganisation()}
          onCreated={(created) => navigate(`/${created.id}`)}
        />
      </Empty>
    </main>
  );
}

function NotHere({ what }: { what: string }) {
  return (
    <Empty title={`This ${what} is not available`}>
      <p>It may have been removed, or your account cannot open it.</p>
      <NavLink to="/" onClick={() => localStorage.removeItem(LAST_PLACE)}>
        Go to your documents
      </NavLink>
    </Empty>
  );
}

type PickerProps = { organisations: Organisation[]; current?: Organisation };

function OrganisationPicker({ organisations, current }: PickerProps) {
  const navigate = useNavigate();
  const create = useCreateOrganisation();
  const [adding, setAdding] = useState(false);
  return (
    <div className="organisation">
      <label htmlFor="organisation">Organisation</label>
      <select
        id="organisation"
        value={current?.id ?? ""}
        onChange={({ target }) =>
          target.value === "new" ? setAdding(true) : navigate(`/${target.value}`)
        }
      >
        {!current && <option value="">Choose one</option>}
        {organisations.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
        <option value="new">New organisation…</option>
      </select>
      {adding && (
        <NameForm
          label="Organisation name"
          button="Create"
          create={create}
          onCreated={(created) => {
            setAdding(false);
            navigate(`/${created.id}`);
          }}
        />
      )}
    </div>
  );
}

const canEdit = (organisation: Organisation) => organisation.role !== "viewer";

function KnowledgeBaseList({ organisation }: { organisation: Organisation }) {
  const knowledgeBases = useKnowledgeBases(organisation.id);
  const [adding, setAdding] = useState(false);
  return (
    <nav aria-label="Knowledge bases">
      <h2>Knowledge bases</h2>
      <ul>
        {knowledgeBases.data?.map((kb) => (
          <li key={kb.id}>
            <NavLink to={`/${organisation.id}/${kb.id}`}>{kb.name}</NavLink>
          </li>
        ))}
      </ul>
      {canEdit(organisation) &&
        (adding ? (
          <NewKnowledgeBase organisation={organisation} onDone={() => setAdding(false)} />
        ) : (
          <button type="button" className="quiet" onClick={() => setAdding(true)}>
            New knowledge base
          </button>
        ))}
    </nav>
  );
}

function NewKnowledgeBase(props: { organisation: Organisation; onDone?: () => void }) {
  const navigate = useNavigate();
  const { id } = props.organisation;
  return (
    <NameForm<KnowledgeBase>
      label="Knowledge base name"
      button="Create"
      create={useCreateKnowledgeBase(id)}
      onCreated={(created) => {
        props.onDone?.();
        navigate(`/${id}/${created.id}/documents`);
      }}
    />
  );
}

function Account({ email }: { email: string }) {
  const logout = useLogout();
  return (
    <div className="account">
      <span title={email}>{email}</span>
      <button
        type="button"
        className="quiet"
        disabled={logout.isPending}
        onClick={() => logout.mutate()}
      >
        Sign out
      </button>
      <Problem error={logout.error} />
    </div>
  );
}

/** The frame of one knowledge base, or the way to a first one. */
export function KnowledgeBaseFrame() {
  const { organisation } = useOutletContext<OrganisationPlace>();
  const { kbId } = useParams();
  const knowledgeBases = useKnowledgeBases(organisation.id);

  if (knowledgeBases.isPending) return <Loading />;
  if (knowledgeBases.isError) return <Problem error={knowledgeBases.error} />;

  const [first] = knowledgeBases.data;
  if (!kbId && first) return <Navigate to={`/${organisation.id}/${first.id}`} replace />;
  if (!kbId) {
    return canEdit(organisation) ? (
      <Empty title="Create your first knowledge base">
        <p>A knowledge base is a set of documents that you search and ask about together.</p>
        <NewKnowledgeBase organisation={organisation} />
      </Empty>
    ) : (
      <Empty title="No knowledge bases yet">
        <p>An owner or editor of {organisation.name} has to create one.</p>
      </Empty>
    );
  }

  const current = knowledgeBases.data.find((kb) => kb.id === kbId);
  if (!current) return <NotHere what="knowledge base" />;

  const base = `/${organisation.id}/${kbId}`;
  localStorage.setItem(LAST_PLACE, base);
  const place: Place = {
    path: { org_id: organisation.id, kb_id: kbId },
    canEdit: canEdit(organisation),
  };
  return (
    <>
      <header className="kb-head">
        <h1>
          <span>{organisation.name} / </span>
          {current.name}
        </h1>
        <nav aria-label="Pages" className="tabs">
          <NavLink to={`${base}/ask`}>Ask</NavLink>
          <NavLink to={`${base}/search`}>Search</NavLink>
          <NavLink to={`${base}/documents`}>Documents</NavLink>
        </nav>
      </header>
      {/* The key starts each knowledge base with empty forms. */}
      <Outlet key={kbId} context={place} />
    </>
  );
}
