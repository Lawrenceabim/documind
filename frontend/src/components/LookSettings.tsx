import { useSetting } from "../lib/settings";

export function LookSettings() {
  const [theme, setTheme] = useSetting("theme");
  const [motion, setMotion] = useSetting("motion");
  return (
    <div className="look">
      <button
        type="button"
        className="quiet"
        onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
      >
        {theme === "dark" ? "Light mode" : "Dark mode"}
      </button>
      <button
        type="button"
        className="quiet"
        onClick={() => setMotion(motion === "on" ? "off" : "on")}
      >
        {motion === "on" ? "Stop motion" : "Start motion"}
      </button>
    </div>
  );
}
