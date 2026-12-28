import type { ReactNode } from "react";
import type { Passage } from "../api/queries";
import { type Piece, placeOf } from "../lib/text";
import { Marked } from "./ui";

type Props = { passage: Passage; pieces: Piece[]; badge?: ReactNode };

/** A passage with the document, page and section it came from. */
export function Source({ passage, pieces, badge }: Props) {
  return (
    <>
      <header className="source-head">
        {badge}
        <strong>{passage.document_name}</strong>
        <span>{placeOf(passage)}</span>
      </header>
      <p className="passage">
        <Marked pieces={pieces} />
      </p>
    </>
  );
}
