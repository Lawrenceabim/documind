import type { ReactNode } from "react";
import type { Passage } from "../api/queries";
import { formatScore, type Piece, placeOf } from "../lib/text";
import { Marked } from "./ui";

type Props = { passage: Passage; pieces: Piece[]; badge?: ReactNode };

/** Where a passage came from: document, page, section, place in the index and score. */
export function SourceHead({ passage, badge }: Omit<Props, "pieces">) {
  return (
    <span className="source-head">
      {badge}
      <strong>{passage.document_name}</strong>
      <span className="place">{placeOf(passage)}</span>
      <span className="facts">
        <span title="Place of the passage in its document, counted from 0">
          passage {passage.position}
        </span>
        <span title="Only comparable within one search">score {formatScore(passage.score)}</span>
      </span>
    </span>
  );
}

export function Source({ passage, pieces, badge }: Props) {
  return (
    <>
      <SourceHead passage={passage} badge={badge} />
      <p className="passage">
        <Marked pieces={pieces} />
      </p>
    </>
  );
}
