import type { ReactNode } from "react";
import type { Passage } from "../api/queries";
import { matchOf, type Piece, placeOf, shortPlaceOf } from "../lib/text";
import { Marked } from "./ui";

type Props = { passage: Passage; pieces: Piece[]; badge?: ReactNode };

/** Where a passage came from, and how search found it. */
export function SourceHead({ passage, badge }: Omit<Props, "pieces">) {
  const match = matchOf(passage);
  return (
    <span className="source-head">
      {badge}
      <strong title={passage.document_name}>{passage.document_name}</strong>
      <span className="place" title={placeOf(passage)}>
        {shortPlaceOf(passage)}
      </span>
      {match && (
        <span
          className="match"
          title={`Place in the list of each search. Both together give a score of ${passage.score.toFixed(4)}.`}
        >
          {match}
        </span>
      )}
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
