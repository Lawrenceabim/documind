import { useState } from "react";
import { useNavigate } from "react-router";
import { type KnowledgeBase, useDeleteKnowledgeBase, useUpdateKnowledgeBase } from "../api/queries";
import { ConfirmDialog, FormDialog } from "./Dialog";
import type { Place } from "./Shell";

/** What people say about a knowledge base, when they make one and when they change it. */
export function KnowledgeBaseFields({ now }: { now?: KnowledgeBase }) {
  return (
    <>
      <label>
        Name
        <input name="name" required maxLength={120} autoComplete="off" defaultValue={now?.name} />
      </label>
      <label>
        Description <span className="optional">(optional)</span>
        <textarea name="description" rows={2} maxLength={300} defaultValue={now?.description} />
      </label>
    </>
  );
}

export function knowledgeBaseOf(form: FormData) {
  return {
    name: String(form.get("name")).trim(),
    description: String(form.get("description")).trim(),
  };
}

type ActionsProps = { path: Place["path"]; knowledgeBase: KnowledgeBase };

/** Rename and delete, for people who may edit. The API checks that again. */
export function KnowledgeBaseActions({ path, knowledgeBase }: ActionsProps) {
  const navigate = useNavigate();
  const update = useUpdateKnowledgeBase(path);
  const remove = useDeleteKnowledgeBase(path);
  const [open, setOpen] = useState<"rename" | "delete">();
  const close = () => {
    setOpen(undefined);
    update.reset();
    remove.reset();
  };
  return (
    <div className="kb-actions">
      <button type="button" className="quiet" onClick={() => setOpen("rename")}>
        Rename
      </button>
      <button type="button" className="quiet" onClick={() => setOpen("delete")}>
        Delete
      </button>
      {open === "rename" && (
        <FormDialog
          title="Rename knowledge base"
          action="Save"
          pending={update.isPending}
          error={update.error}
          onClose={close}
          onSubmit={(form) => update.mutate(knowledgeBaseOf(form), { onSuccess: close })}
        >
          <KnowledgeBaseFields now={knowledgeBase} />
        </FormDialog>
      )}
      {open === "delete" && (
        <ConfirmDialog
          title={`Delete ${knowledgeBase.name}?`}
          action="Delete knowledge base"
          pending={remove.isPending}
          error={remove.error}
          onClose={close}
          onConfirm={async () => {
            const isGone = await remove.mutateAsync().then(
              () => true,
              () => false,
            );
            if (isGone) navigate(`/${path.org_id}`, { replace: true });
          }}
        >
          Everyone in this organisation loses it, with all its documents. API keys that only work
          inside it stop working. This cannot be undone.
        </ConfirmDialog>
      )}
    </div>
  );
}
