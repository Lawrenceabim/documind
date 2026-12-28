import type { ReactNode } from "react";
import type { Piece } from "../lib/text";

export type Tone = "ok" | "wait" | "bad" | "off";

export function Marked({ pieces }: { pieces: Piece[] }) {
  return pieces.map(
    (piece, index) =>
      // The pieces of one text never change order, so their place identifies them.
      // biome-ignore-start lint/suspicious/noArrayIndexKey: see above
      piece.marked ? <mark key={index}>{piece.text}</mark> : <span key={index}>{piece.text}</span>,
    // biome-ignore-end lint/suspicious/noArrayIndexKey: see above
  );
}

export function Status({ tone, children }: { tone: Tone; children: ReactNode }) {
  return <span className={`status ${tone}`}>{children}</span>;
}

export function Problem({ error }: { error: Error | string | null | undefined }) {
  if (!error) return null;
  return (
    <p className="problem" role="alert">
      {typeof error === "string" ? error : error.message}
    </p>
  );
}

export function Loading({ children = "Loading" }: { children?: ReactNode }) {
  return (
    <p className="loading" role="status">
      <span className="spinner" aria-hidden="true" />
      {children}
    </p>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      {children}
    </div>
  );
}

/** A heading for a page or a part of one, with room for facts or buttons beside it. */
export function Section(props: { title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="panel">
      <header className="panel-head">
        <h2>{props.title}</h2>
        {props.note && <p>{props.note}</p>}
      </header>
      {props.children}
    </section>
  );
}
