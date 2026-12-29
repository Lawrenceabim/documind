import { useSyncExternalStore } from "react";

/** Choices about how the site looks. They stay in this browser. The first one is the default. */
const SETTINGS = {
  theme: ["dark", "light"],
  motion: ["on", "off"],
} as const;

type Name = keyof typeof SETTINGS;
type Value<N extends Name> = (typeof SETTINGS)[N][number];

const CHANGED = "documind.settings";

function read<N extends Name>(name: N): Value<N> {
  const [standard, other] = SETTINGS[name];
  return localStorage.getItem(`documind.${name}`) === other ? other : standard;
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", onChange); // changed in another tab
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useSetting<N extends Name>(name: N): [Value<N>, (value: Value<N>) => void] {
  const value = useSyncExternalStore(subscribe, () => read(name));
  return [
    value,
    (next) => {
      localStorage.setItem(`documind.${name}`, next);
      window.dispatchEvent(new Event(CHANGED));
    },
  ];
}

/** Keeps the colours of the page in step with the setting. Call it before the first render. */
export function applyTheme() {
  const apply = () => {
    document.documentElement.dataset.theme = read("theme");
  };
  apply();
  subscribe(apply);
}
