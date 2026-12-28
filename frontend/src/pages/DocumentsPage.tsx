import { Fragment, useRef, useState } from "react";
import { useOutletContext } from "react-router";
import { ApiError } from "../api/client";
import {
  type Document,
  useDeleteDocument,
  useDocuments,
  useUpload,
  useVersions,
} from "../api/queries";
import type { Place } from "../components/Shell";
import { Empty, Loading, Problem, Status } from "../components/ui";
import { formatDate, formatSize, statusOf } from "../lib/text";

// The API checks these again. Checking here saves waiting for a large file to be refused.
const FILE_TYPES = ".pdf,.docx,.md,.txt";
const MAX_BYTES = 25 * 1024 * 1024;

type Notice = {
  id: number;
  name: string;
  text: string;
  tone: "ok" | "bad" | "wait";
  /** Set when the name is taken: the file, and the document it could replace. */
  conflict?: { file: File; documentId: string };
};

let nextId = 1;

export function DocumentsPage() {
  const { path, canEdit } = useOutletContext<Place>();
  const documents = useDocuments(path);
  const upload = useUpload(path);
  const [notices, setNotices] = useState<Notice[]>([]);

  const dismiss = (id: number) => setNotices((all) => all.filter((n) => n.id !== id));

  async function send(file: File, replaces?: string) {
    const id = nextId++;
    const show = (notice: Omit<Notice, "id" | "name">) =>
      setNotices((all) => [...all.filter((n) => n.id !== id), { id, name: file.name, ...notice }]);

    if (file.size > MAX_BYTES) {
      return show({ text: "is larger than 25 MB, so it was not uploaded.", tone: "bad" });
    }
    show({ text: "is uploading.", tone: "wait" });
    try {
      const { isNew } = await upload.mutateAsync({ file, replaces });
      if (isNew)
        dismiss(id); // it is in the list now, with its own status
      else show({ text: "is already here, so nothing changed.", tone: "ok" });
    } catch (error) {
      const taken = error instanceof ApiError && error.status === 409 && !replaces;
      const documentId = taken && (error.body as { document_id?: string }).document_id;
      if (documentId) {
        const text = "has the name of a document that is already here, with different contents.";
        show({ text, tone: "bad", conflict: { file, documentId } });
      } else {
        show({ text: `was not uploaded. ${(error as Error).message}`, tone: "bad" });
      }
    }
  }

  async function sendAll(files: Iterable<File>) {
    for (const file of files) await send(file);
  }

  const list = documents.data?.pages.flatMap((page) => page.results) ?? [];
  return (
    <section>
      {canEdit && <DropArea onFiles={sendAll} />}
      <ul className="notices" aria-live="polite">
        {notices.map(({ id, name, text, tone, conflict }) => (
          <li key={id} className={tone}>
            <span>
              <strong>{name}</strong> {text}
            </span>
            {conflict && (
              <button
                type="button"
                onClick={() => {
                  dismiss(id);
                  send(conflict.file, conflict.documentId);
                }}
              >
                Replace it
              </button>
            )}
            {tone !== "wait" && (
              <button type="button" className="quiet" onClick={() => dismiss(id)}>
                Dismiss
              </button>
            )}
          </li>
        ))}
      </ul>
      {documents.isPending && <Loading />}
      <Problem error={documents.error} />
      {documents.isSuccess && list.length === 0 && (
        <Empty title="No documents yet">
          <p>
            {canEdit
              ? "Upload one above. It can be searched a few seconds later."
              : "An owner or editor has to upload the first one."}
          </p>
        </Empty>
      )}
      {list.length > 0 && (
        <div className="table-wrap">
          <table className="documents">
            <thead>
              <tr>
                <th>Document</th>
                <th>Status</th>
                <th>Version</th>
                <th className="number">Passages</th>
                <th className="number">Size</th>
                <th>Added</th>
                {canEdit && <th aria-label="Actions" />}
              </tr>
            </thead>
            <tbody>
              {list.map((document) => (
                <DocumentRow
                  key={document.id}
                  document={document}
                  canEdit={canEdit}
                  onReplace={(file) => send(file, document.id)}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {documents.hasNextPage && (
        <button type="button" className="quiet" onClick={() => documents.fetchNextPage()}>
          Show more
        </button>
      )}
    </section>
  );
}

function DropArea({ onFiles }: { onFiles: (files: File[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    // Dropping is a shortcut for the button inside, which works with a keyboard.
    // biome-ignore lint/a11y/noStaticElementInteractions: see above
    <div
      className={over ? "drop over" : "drop"}
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        onFiles([...event.dataTransfer.files]);
      }}
    >
      <button type="button" onClick={() => input.current?.click()}>
        Upload documents
      </button>
      <p>or drop them here. PDF, Word, Markdown or text, up to 25 MB each.</p>
      <input
        ref={input}
        type="file"
        aria-label="Documents to upload"
        accept={FILE_TYPES}
        multiple
        hidden
        onChange={({ target }) => {
          onFiles([...(target.files ?? [])]);
          target.value = ""; // so the same file can be chosen again
        }}
      />
    </div>
  );
}

type RowProps = { document: Document; canEdit: boolean; onReplace: (file: File) => void };

function DocumentRow({ document, canEdit, onReplace }: RowProps) {
  const { path } = useOutletContext<Place>();
  const remove = useDeleteDocument(path);
  const [confirming, setConfirming] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const status = statusOf(document);
  const searchable = document.searchable_version;
  return (
    <Fragment>
      <tr>
        <td>
          <strong>{document.name}</strong>
          {document.error && <p className="bad">{document.error}</p>}
          <Problem error={remove.error} />
        </td>
        <td>
          <Status tone={status.tone}>{status.label}</Status>
        </td>
        <td>
          <button
            type="button"
            className="quiet version"
            aria-expanded={open}
            aria-label={`Versions of ${document.name}`}
            onClick={() => setOpen(!open)}
          >
            v{document.version}
          </button>
          {searchable !== null && searchable !== document.version && (
            <p>search uses v{searchable}</p>
          )}
        </td>
        <td className="number">{document.chunk_count}</td>
        <td className="number">{formatSize(document.size_bytes)}</td>
        <td>{formatDate(document.created_at)}</td>
        {canEdit && (
          <td>
            <div className="actions">
              {confirming ? (
                <>
                  <span>Delete it for everyone?</span>
                  <button
                    type="button"
                    className="danger"
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(document.id)}
                  >
                    Delete
                  </button>
                  <button type="button" className="quiet" onClick={() => setConfirming(false)}>
                    Keep
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="quiet"
                    aria-label={`Replace ${document.name}`}
                    onClick={() => input.current?.click()}
                  >
                    Replace
                  </button>
                  <button
                    type="button"
                    className="quiet"
                    aria-label={`Delete ${document.name}`}
                    onClick={() => setConfirming(true)}
                  >
                    Delete
                  </button>
                </>
              )}
              <input
                ref={input}
                type="file"
                aria-label={`New version of ${document.name}`}
                accept={FILE_TYPES}
                hidden
                onChange={({ target }) => {
                  const file = target.files?.[0];
                  if (file) onReplace(file);
                  target.value = "";
                }}
              />
            </div>
          </td>
        )}
      </tr>
      {open && (
        <tr className="versions">
          <td colSpan={canEdit ? 7 : 6}>
            <Versions document={document} />
          </td>
        </tr>
      )}
    </Fragment>
  );
}

function Versions({ document }: { document: Document }) {
  const { path } = useOutletContext<Place>();
  const versions = useVersions(path, document.id, `${document.version} ${document.status}`);
  if (versions.isPending) return <Loading />;
  if (versions.isError) return <Problem error={versions.error} />;
  return (
    <table>
      <thead>
        <tr>
          <th>Version</th>
          <th>File</th>
          <th>Status</th>
          <th className="number">Passages</th>
          <th className="number">Size</th>
          <th>SHA-256</th>
          <th>Uploaded</th>
        </tr>
      </thead>
      <tbody>
        {versions.data.map((version) => (
          <tr key={version.number}>
            <td>
              <code>v{version.number}</code>
            </td>
            <td>{version.name}</td>
            <td>{VERSION_STATUS[version.status]}</td>
            <td className="number">{version.chunk_count}</td>
            <td className="number">{formatSize(version.size_bytes)}</td>
            <td>
              <code title={version.sha256}>{version.sha256.slice(0, 12)}</code>
            </td>
            <td>{new Date(version.created_at).toLocaleString()}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const VERSION_STATUS = {
  pending: "Indexing",
  ready: "Used by search",
  failed: "Failed",
  replaced: "Replaced",
};
