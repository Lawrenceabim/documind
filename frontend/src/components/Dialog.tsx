import { type ReactNode, useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";
import { Problem } from "./ui";

type DialogProps = { title: string; onClose: () => void; children: ReactNode };

/** The browser's own dialog: it keeps the focus inside, and Escape closes it. */
function Dialog({ title, onClose, children }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  // In the body, so that it does not take over the colours of the sidebar.
  return createPortal(
    // biome-ignore lint/a11y/useKeyWithClickEvents: Escape already closes it from the keyboard
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault(); // React removes it
        onClose();
      }}
      onClick={(event) => event.target === dialog.current && onClose()}
    >
      <div>
        <h2 id={titleId}>{title}</h2>
        {children}
      </div>
    </dialog>,
    document.body,
  );
}

type FormDialogProps = DialogProps & {
  action: string;
  pending: boolean;
  error: Error | null;
  onSubmit: (form: FormData) => void;
};

/** A dialog with fields. It stays open until the parent takes it away, so errors can show. */
export function FormDialog(props: FormDialogProps) {
  return (
    <Dialog title={props.title} onClose={props.onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault(); // keeps what was typed when the server says no
          props.onSubmit(new FormData(event.currentTarget));
        }}
      >
        {props.children}
        <Problem error={props.error} />
        <DialogActions>
          <button type="button" className="quiet" onClick={props.onClose}>
            Cancel
          </button>
          <button type="submit" disabled={props.pending}>
            {props.action}
          </button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

type ConfirmDialogProps = DialogProps & {
  action: string;
  pending: boolean;
  error: Error | null;
  onConfirm: () => void;
};

/** Asks before something that cannot be undone. The safe button has the focus. */
export function ConfirmDialog(props: ConfirmDialogProps) {
  return (
    <Dialog title={props.title} onClose={props.onClose}>
      <p>{props.children}</p>
      <Problem error={props.error} />
      <DialogActions>
        <button type="button" className="quiet" onClick={props.onClose}>
          Cancel
        </button>
        <button type="button" className="danger" disabled={props.pending} onClick={props.onConfirm}>
          {props.action}
        </button>
      </DialogActions>
    </Dialog>
  );
}

function DialogActions({ children }: { children: ReactNode }) {
  return <div className="dialog-actions">{children}</div>;
}
