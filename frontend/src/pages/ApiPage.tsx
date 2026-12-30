import { useState } from "react";
import { useOutletContext } from "react-router";
import {
  type ApiKey,
  useApiKeys,
  useCreateApiKey,
  useKnowledgeBases,
  useRevokeApiKey,
  useUsage,
} from "../api/queries";
import { REPOSITORY } from "../components/Copyright";
import { ConfirmDialog } from "../components/Dialog";
import type { OrganisationPlace } from "../components/Shell";
import { Loading, Problem, Section, Status } from "../components/ui";
import { formatDate } from "../lib/text";
import { useTitle } from "../lib/title";

// Only the Docker setup serves the pages with the reference. Elsewhere the plain file has to do.
const API_REFERENCE = ["localhost", "127.0.0.1"].includes(location.hostname)
  ? "http://localhost:8000/api/docs/"
  : `${REPOSITORY}/blob/main/frontend/openapi.yml`;

export function ApiPage() {
  const { organisation } = useOutletContext<OrganisationPlace>();
  useTitle("API keys and usage");
  return (
    <>
      <header className="page-head">
        <h1>
          <span>{organisation.name} / </span>API keys and usage
        </h1>
        <p>
          Scripts and other apps use the same API as this site.{" "}
          <a href={API_REFERENCE} target="_blank" rel="noreferrer">
            API reference
          </a>
        </p>
      </header>
      <Usage orgId={organisation.id} />
      {organisation.role === "owner" ? (
        <ApiKeys orgId={organisation.id} />
      ) : (
        <Section title="API keys">
          <p>Only owners of {organisation.name} can see and create keys.</p>
        </Section>
      )}
    </>
  );
}

function Usage({ orgId }: { orgId: string }) {
  const usage = useUsage(orgId);
  if (usage.isPending) return <Loading />;
  if (usage.isError) return <Problem error={usage.error} />;
  const { uploads, answers, resets_at } = usage.data;
  const time = new Date(resets_at).toLocaleTimeString(undefined, { timeStyle: "short" });
  return (
    <Section title="Used today" note={`Starts again at ${time}, which is midnight UTC.`}>
      <div className="meters">
        <Meter label="Uploads" {...uploads} />
        <Meter label="Answers" {...answers} />
      </div>
    </Section>
  );
}

function Meter({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  if (limit === null)
    return (
      <div className="meter">
        <span>{label}</span>
        <span>
          <strong>{used}</strong>, no daily limit
        </span>
      </div>
    );
  return (
    <div className="meter">
      <span>{label}</span>
      <span>
        <strong>{used}</strong> of {limit}
      </span>
      <meter min={0} max={limit || 1} high={limit * 0.8} value={used} aria-label={label} />
    </div>
  );
}

function ApiKeys({ orgId }: { orgId: string }) {
  const keys = useApiKeys(orgId);
  const knowledgeBases = useKnowledgeBases(orgId);
  const nameOf = (id: string | null | undefined) =>
    id ? (knowledgeBases.data?.find((kb) => kb.id === id)?.name ?? "One, now deleted") : "All";
  return (
    <Section title="API keys" note="A key works until you revoke it.">
      <NewKey orgId={orgId} />
      {keys.isPending && <Loading />}
      <Problem error={keys.error} />
      {keys.data && keys.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Starts with</th>
                <th>Access</th>
                <th>Knowledge base</th>
                <th>Created</th>
                <th>Last used</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {keys.data.map((key) => (
                <KeyRow
                  key={key.id}
                  orgId={orgId}
                  apiKey={key}
                  scope={nameOf(key.knowledge_base)}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {keys.data?.length === 0 && <p>There are no keys yet.</p>}
    </Section>
  );
}

function KeyRow({ orgId, apiKey, scope }: { orgId: string; apiKey: ApiKey; scope: string }) {
  const revoke = useRevokeApiKey(orgId);
  const [confirming, setConfirming] = useState(false);
  return (
    <tr>
      <td>
        <strong>{apiKey.name}</strong>
      </td>
      <td>
        <code>{apiKey.prefix}…</code>
      </td>
      <td>{apiKey.access === "write" ? "Read and write" : "Read"}</td>
      <td>{scope}</td>
      <td className="date" title={apiKey.created_by ?? undefined}>
        {formatDate(apiKey.created_at)}
      </td>
      <td className="date">{apiKey.last_used_at ? formatDate(apiKey.last_used_at) : "Never"}</td>
      <td>
        {apiKey.revoked_at ? (
          <Status tone="off">Revoked</Status>
        ) : (
          <div className="actions">
            <Status tone="ok">Active</Status>
            <button
              type="button"
              className="quiet"
              aria-label={`Revoke ${apiKey.name}`}
              onClick={() => setConfirming(true)}
            >
              Revoke
            </button>
            {confirming && (
              <ConfirmDialog
                title={`Revoke ${apiKey.name}?`}
                action="Revoke key"
                pending={revoke.isPending}
                error={revoke.error}
                onClose={() => setConfirming(false)}
                onConfirm={() => revoke.mutate(apiKey.id)}
              >
                Programs that use this key stop working at once. This cannot be undone, but you can
                create a new key.
              </ConfirmDialog>
            )}
          </div>
        )}
      </td>
    </tr>
  );
}

function NewKey({ orgId }: { orgId: string }) {
  const create = useCreateApiKey(orgId);
  const knowledgeBases = useKnowledgeBases(orgId);

  async function submit(form: FormData) {
    await create
      .mutateAsync({
        name: String(form.get("name")).trim(),
        access: form.get("access") === "write" ? "write" : "read",
        knowledge_base: String(form.get("knowledge_base")) || null,
      })
      .catch(() => {}); // shown below the form
  }

  if (create.data) return <Secret token={create.data.key} orgId={orgId} onDone={create.reset} />;
  return (
    <form
      className="new-key"
      onSubmit={(event) => {
        event.preventDefault(); // keeps the fields when the server says no
        submit(new FormData(event.currentTarget));
      }}
    >
      <label>
        Name
        <input name="name" required maxLength={100} autoComplete="off" />
      </label>
      <label>
        Access
        <select name="access" defaultValue="read">
          <option value="read">Read: list, search and ask</option>
          <option value="write">Read and write: also upload and delete</option>
        </select>
      </label>
      <label>
        Knowledge base
        <select name="knowledge_base" defaultValue="">
          <option value="">All</option>
          {knowledgeBases.data?.map((kb) => (
            <option key={kb.id} value={kb.id}>
              {kb.name}
            </option>
          ))}
        </select>
      </label>
      <button type="submit" disabled={create.isPending}>
        Create key
      </button>
      <Problem error={create.error} />
    </form>
  );
}

function Secret(props: { token: string; orgId: string; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  const example = `$key = "${props.token}"
Invoke-RestMethod "${location.origin}/api/v1/organisations/${props.orgId}/knowledge-bases/" -Headers @{ Authorization = "Bearer $key" }`;
  return (
    <div className="notice" role="status">
      <strong>Copy this key now. It is never shown again.</strong>
      <div className="field-row">
        <input
          readOnly
          value={props.token}
          aria-label="New API key"
          onFocus={(e) => e.target.select()}
        />
        <button
          type="button"
          onClick={() => navigator.clipboard.writeText(props.token).then(() => setCopied(true))}
        >
          {copied ? "Copied" : "Copy"}
        </button>
        <button type="button" className="quiet" onClick={props.onDone}>
          Done
        </button>
      </div>
      <p>Try it in PowerShell:</p>
      <pre>{example}</pre>
    </div>
  );
}
