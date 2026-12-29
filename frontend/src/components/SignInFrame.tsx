import type { ReactNode } from "react";
import { Link } from "react-router";
import { EXAMPLES } from "../lib/example";
import { Scene } from "./Scene";

/** The page around signing in and choosing a new password. */
export function SignInFrame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="login">
      <div className="login-picture">
        <Scene kind="scanner" story={EXAMPLES[0].story} />
      </div>
      <main>
        <Link to="/" className="logo">
          <img src="/icon.svg" alt="" width="30" height="30" />
          DocuMind
        </Link>
        <h1>{title}</h1>
        {children}
      </main>
    </div>
  );
}
