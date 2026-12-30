import { useIsMutating } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  Link,
  NavLink,
  Outlet,
  useMatch,
  useNavigate,
  useOutletContext,
  useParams,
} from "react-router";
import {
  type KnowledgeBase,
  type Organisation,
  useCreateKnowledgeBase,
  useCreateOrganisation,
  useDeleteAccount,
  useKnowledgeBases,
  useLanguageModel,
  useLogout,
  useOrganisations,
  useSession,
} from "../api/queries";
import { LAST_PLACE, usePins } from "../lib/settings";
import { formatDate } from "../lib/text";
import { useTitle } from "../lib/title";
import { Bits } from "./Bits";
import { COPYRIGHT, REPOSITORY } from "./Copyright";
import { ConfirmDialog, FormDialog } from "./Dialog";
import { Forward } from "./Forward";
import { KnowledgeBaseFields, KnowledgeBaseMenu, knowledgeBaseOf } from "./KnowledgeBase";
import { LookSettings } from "./LookSettings";
import { NameForm } from "./NameForm";
import { Empty, Icon, Loading, Problem, Status } from "./ui";

/** What the pages get from the frame around them. */
export type OrganisationPlace = { organisation: Organisation };
export type Place = {
  path: { org_id: string; kb_id: string };
  name: string;
  canEdit: boolean;
};

/** The frame of the site. It chooses the organisation from the address. */
export function Shell() {
  const session = useSession();
  const organisations = useOrganisations();
  const { orgId } = useParams();

  const main = useRef<HTMLElement>(null);
  // The model needs the whole processor while it writes an answer.
  const working = useIsMutating() > 0;
  // Ask has a scene of its own.
  const isAsking = useMatch("/:orgId/:kbId/ask") !== null;

  if (organisations.isPending) return <Loading />;
  if (organisations.isError) return <Problem error={organisations.error} />;

  const organisation = organisations.data.find((o) => o.id === orgId);
  const isDemo = session.data?.user?.is_demo ?? false;
  const canAdd = session.data?.limits.can_add_organisations ?? false;
  const expires = session.data?.user?.expires_at;
  if (organisations.data.length === 0 && !isDemo) return <FirstOrganisation />;
  if (!orgId) return <Forward to={lastPlace(organisations.data)} />;

  return (
    <div className="shell">
      {!isAsking && <Bits under={main} paused={working} />}
      <aside>
        {/* Not "/", which leads back to the documents while somebody is signed in. */}
        <Link to="/about" className="logo">
          <img src="/icon.svg" alt="" width="30" height="30" />
          DocuMind
        </Link>
        {!isDemo && (canAdd || organisations.data.length > 1) && (
          <OrganisationPicker
            organisations={organisations.data}
            current={organisation}
            canAdd={canAdd}
          />
        )}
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
                <li>
                  <NavLink to="/about">About DocuMind</NavLink>
                </li>
              </ul>
            </nav>
            <ModelStatus />
          </>
        )}
        <LookSettings />
        <Account
          name={isDemo ? "Demo visitor" : (session.data?.user?.email ?? "")}
          canDelete={Boolean(expires)}
        />
        <p className="copyright">
          <a href={REPOSITORY}>{COPYRIGHT}</a>
        </p>
      </aside>
      <main ref={main}>
        {isDemo && (
          <p className="demo-note">
            This is a read-only demo about public documents. An outside AI service may write the
            answers, so do not type anything private.
            {session.data?.sign_up_available && (
              <>
                {" "}
                <Link to="/sign-up">Create an account</Link> to try your own document.
              </>
            )}
          </p>
        )}
        {expires && (
          <p className="demo-note">
            Your account and documents are deleted on {formatDate(expires)}. Passages from them go
            to an outside AI service when you ask, so do not upload anything confidential.{" "}
            <Link to="/privacy">What happens to your data</Link>
          </p>
        )}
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
  const form = useRef<HTMLDivElement>(null);
  return (
    <main className="alone">
      <Bits under={form} />
      <div ref={form}>
        <p className="logo">
          <img src="/icon.svg" alt="" width="30" height="30" />
          DocuMind
        </p>
        <h1>Name your organisation</h1>
        <p>It keeps your documents apart from everyone else's. A team or company name works.</p>
        <NameForm
          label="Organisation name"
          button="Create"
          create={useCreateOrganisation()}
          onCreated={(created) => navigate(`/${created.id}`)}
        />
      </div>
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

type PickerProps = { organisations: Organisation[]; current?: Organisation; canAdd: boolean };

function OrganisationPicker({ organisations, current, canAdd }: PickerProps) {
  const navigate = useNavigate();
  const create = useCreateOrganisation();
  const [adding, setAdding] = useState(false);
  const close = () => {
    setAdding(false);
    create.reset();
  };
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
        {canAdd && <option value="new">New organisation…</option>}
      </select>
      {adding && (
        <FormDialog
          title="New organisation"
          action="Create organisation"
          pending={create.isPending}
          error={create.error}
          onClose={close}
          onSubmit={async (form) => {
            const created = await create
              .mutateAsync(String(form.get("name")).trim())
              .catch(() => null);
            if (!created) return;
            close();
            navigate(`/${created.id}`);
          }}
        >
          <p>It has its own documents, members and API keys. Nobody else can see them.</p>
          <label>
            Name
            <input name="name" required maxLength={120} autoComplete="off" />
          </label>
        </FormDialog>
      )}
    </div>
  );
}

const canEdit = (organisation: Organisation) => organisation.role !== "viewer";

function KnowledgeBaseList({ organisation }: { organisation: Organisation }) {
  const knowledgeBases = useKnowledgeBases(organisation.id);
  const [adding, setAdding] = useState(false);
  const { kbId } = useParams();
  const list = useRef<HTMLUListElement>(null);
  const count = knowledgeBases.data?.length;
  const [pins, togglePin] = usePins();
  const isPinned = (kb: KnowledgeBase) => pins.includes(kb.id);
  const items = knowledgeBases.data ?? [];
  const pinnedFirst = [...items.filter(isPinned), ...items.filter((kb) => !isPinned(kb))];

  // On a phone this list scrolls sideways, and the open one could be out of sight.
  useEffect(() => {
    const active = count && kbId && list.current?.querySelector<HTMLElement>(".active");
    if (active && list.current) list.current.scrollLeft = active.offsetLeft - 12;
  }, [kbId, count]);

  return (
    <nav aria-label="Knowledge bases">
      {canEdit(organisation) && (
        <button type="button" className="new-kb" onClick={() => setAdding(true)}>
          <Icon name="plus" />
          New knowledge base
        </button>
      )}
      <h2>Knowledge bases</h2>
      <ul ref={list}>
        {pinnedFirst.map((kb) => (
          <li key={kb.id} className="with-menu">
            <NavLink to={`/${organisation.id}/${kb.id}`} title={kb.name}>
              {isPinned(kb) && <Icon name="pin" />}
              {kb.name}
            </NavLink>
            <KnowledgeBaseMenu
              path={{ org_id: organisation.id, kb_id: kb.id }}
              knowledgeBase={kb}
              canEdit={canEdit(organisation)}
              isPinned={isPinned(kb)}
              onPin={() => togglePin(kb.id)}
            />
          </li>
        ))}
      </ul>
      {adding && <NewKnowledgeBase organisation={organisation} onClose={() => setAdding(false)} />}
    </nav>
  );
}

function NewKnowledgeBase(props: { organisation: Organisation; onClose: () => void }) {
  const navigate = useNavigate();
  const { id } = props.organisation;
  const create = useCreateKnowledgeBase(id);
  return (
    <FormDialog
      title="New knowledge base"
      action="Create and add documents"
      pending={create.isPending}
      error={create.error}
      onClose={props.onClose}
      onSubmit={async (form) => {
        const created = await create.mutateAsync(knowledgeBaseOf(form)).catch(() => null);
        if (!created) return;
        props.onClose();
        navigate(`/${id}/${created.id}`);
      }}
    >
      <p>A set of documents that you search and ask about together.</p>
      <KnowledgeBaseFields />
    </FormDialog>
  );
}

function Account({ name, canDelete }: { name: string; canDelete: boolean }) {
  const logout = useLogout();
  const remove = useDeleteAccount();
  const [confirming, setConfirming] = useState(false);
  return (
    <div className="account">
      <span title={name}>{name}</span>
      <button
        type="button"
        className="quiet"
        disabled={logout.isPending}
        onClick={() => logout.mutate()}
      >
        Sign out
      </button>
      {canDelete && (
        <button type="button" className="quiet" onClick={() => setConfirming(true)}>
          Delete account
        </button>
      )}
      {confirming && (
        <ConfirmDialog
          title="Delete your account?"
          action="Delete everything"
          pending={remove.isPending}
          error={remove.error}
          onClose={() => setConfirming(false)}
          onConfirm={() => remove.mutate()}
        >
          Your account and all your documents are deleted at once. This cannot be undone.
        </ConfirmDialog>
      )}
      <Problem error={logout.error} />
    </div>
  );
}

/** The frame of one knowledge base, or the way to a first one. */
export function KnowledgeBaseFrame() {
  const { organisation } = useOutletContext<OrganisationPlace>();
  const { kbId } = useParams();
  const knowledgeBases = useKnowledgeBases(organisation.id);
  const [adding, setAdding] = useState(false);
  const current = knowledgeBases.data?.find((kb) => kb.id === kbId);
  useTitle(current?.name);

  if (knowledgeBases.isPending) return <Loading />;
  if (knowledgeBases.isError) return <Problem error={knowledgeBases.error} />;

  const [first] = knowledgeBases.data;
  if (!kbId && first) return <Forward to={`/${organisation.id}/${first.id}`} />;
  if (!kbId) {
    return canEdit(organisation) ? (
      <Empty title="Create your first knowledge base">
        <p>A knowledge base is a set of documents that you search and ask about together.</p>
        <button type="button" onClick={() => setAdding(true)}>
          New knowledge base
        </button>
        {adding && (
          <NewKnowledgeBase organisation={organisation} onClose={() => setAdding(false)} />
        )}
      </Empty>
    ) : (
      <Empty title="No knowledge bases yet">
        <p>An owner or editor of {organisation.name} has to create one.</p>
      </Empty>
    );
  }

  if (!current) return <NotHere what="knowledge base" />;

  const base = `/${organisation.id}/${kbId}`;
  localStorage.setItem(LAST_PLACE, base);
  const place: Place = {
    path: { org_id: organisation.id, kb_id: kbId },
    name: current.name,
    canEdit: canEdit(organisation),
  };
  return (
    <>
      <header className="kb-head">
        <div>
          <h1>
            <span>{organisation.name} / </span>
            {current.name}
          </h1>
          {current.description && <p>{current.description}</p>}
        </div>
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
