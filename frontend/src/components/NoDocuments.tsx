import { Link, useOutletContext } from "react-router";
import type { Place } from "./Shell";
import { Empty } from "./ui";

/** Instead of a question or search box that could not find anything. */
export function NoDocuments() {
  const { canEdit } = useOutletContext<Place>();
  return (
    <Empty title="This knowledge base has no documents yet">
      {canEdit ? (
        <>
          <p>Add one, and you can search it and ask about it a few seconds later.</p>
          <Link to="../documents" className="button">
            Add documents
          </Link>
        </>
      ) : (
        <p>An owner or editor has to upload the first one.</p>
      )}
    </Empty>
  );
}
