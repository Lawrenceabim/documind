import "@fontsource-variable/red-hat-mono";
import "@fontsource-variable/saira";
import "@fontsource/saira-extra-condensed/600.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App, createQueryClient } from "./App";
import { applyTheme } from "./lib/settings";
import "./styles.css";

applyTheme();

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <App client={createQueryClient()} />
  </StrictMode>,
);
