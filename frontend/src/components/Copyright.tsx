export const REPOSITORY = "https://github.com/Lawrenceabim/documind";
export const COPYRIGHT = "© 2026 · Bimbo Lawrence Damitan";

export function Copyright() {
  return (
    <p className="copyright">
      {COPYRIGHT} · <a href={`${REPOSITORY}/blob/main/LICENSE`}>MIT License</a>
    </p>
  );
}
