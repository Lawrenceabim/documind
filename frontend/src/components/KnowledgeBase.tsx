import { type ToggleEvent, useId, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";
import {
  type KbPath,
  type KnowledgeBase,
  useDeleteKnowledgeBase,
  useUpdateKnowledgeBase,
} from "../api/queries";
import { LAST_PLACE } from "../lib/settings";
import { ConfirmDialog, FormDialog } from "./Dialog";
import { Icon } from "./ui";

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

type MenuProps = {
  path: KbPath;
  knowledgeBase: KnowledgeBase;
  canEdit: boolean;
  isPinned: boolean;
  onPin: () => void;
};

/** The three dots beside a knowledge base. The API checks again who may edit. */
export function KnowledgeBaseMenu(props: MenuProps) {
  const { path, knowledgeBase, canEdit, isPinned, onPin } = props;
  const navigate = useNavigate();
  const { kbId } = useParams();
  const menuId = useId();
  const dots = useRef<HTMLButtonElement>(null);
  const update = useUpdateKnowledgeBase(path);
  const remove = useDeleteKnowledgeBase(path);
  const [open, setOpen] = useState<"rename" | "delete">();
  const close = () => {
    setOpen(undefined);
    update.reset();
    remove.reset();
  };

  // The browser shows a popover above everything, so it has to be told where the dots are.
  const place = ({ currentTarget: menu, newState }: ToggleEvent<HTMLDivElement>) => {
    const at = dots.current?.getBoundingClientRect();
    if (newState !== "open" || !at) return;
    const { offsetWidth: width, offsetHeight: height } = menu;
    const isLow = at.bottom + height + 12 > innerHeight;
    menu.style.left = `${Math.max(8, Math.min(at.left, innerWidth - width - 8))}px`;
    menu.style.top = `${isLow ? at.top - height - 4 : at.bottom + 4}px`;
  };

  const choice = (name: string, onClick: () => void) => (
    <button type="button" popoverTarget={menuId} popoverTargetAction="hide" onClick={onClick}>
      {name}
    </button>
  );

  return (
    <>
      <button
        ref={dots}
        type="button"
        className="dots"
        popoverTarget={menuId}
        aria-label={`Options for ${knowledgeBase.name}`}
      >
        <Icon name="dots" />
      </button>
      <div id={menuId} popover="auto" className="menu" onToggle={place}>
        {canEdit && choice("Rename", () => setOpen("rename"))}
        {choice(isPinned ? "Unpin" : "Pin", onPin)}
        {canEdit && choice("Delete", () => setOpen("delete"))}
      </div>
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
            if (!isGone) return;
            if (localStorage.getItem(LAST_PLACE)?.endsWith(path.kb_id)) {
              localStorage.removeItem(LAST_PLACE);
            }
            if (kbId === path.kb_id) navigate(`/${path.org_id}`, { replace: true });
          }}
        >
          Everyone in this organisation loses it, with all its documents. API keys that only work
          inside it stop working. This cannot be undone.
        </ConfirmDialog>
      )}
    </>
  );
}
