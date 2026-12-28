import "@fontsource-variable/inter";
import "@fontsource-variable/inter-tight";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App, createQueryClient } from "./App";
import "./styles.css";

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <App client={createQueryClient()} />
  </StrictMode>,
);
