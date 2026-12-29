import { useEffect } from "react";

/** The name of the browser tab. */
export function useTitle(title?: string) {
  useEffect(() => {
    document.title = title ? `${title} | DocuMind` : "DocuMind";
  }, [title]);
}
