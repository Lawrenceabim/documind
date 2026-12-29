import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { EXAMPLES } from "../lib/example";
import { Copyright } from "./Copyright";
import { Scene } from "./Scene";

/** The page around signing in and choosing a new password. */
export function SignInFrame({ title, children }: { title: string; children: ReactNode }) {
  const { state } = useLocation(); // where to go after signing in
  return (
    <div className="login">
      <div className="login-picture">
        <Scene kind="scanner" story={EXAMPLES[0].story} />
      </div>
      <main>
        <Link to="/" state={state} className="logo">
          <img src="/icon.svg" alt="" width="30" height="30" />
          DocuMind
        </Link>
        <h1>{title}</h1>
        {children}
        <Copyright />
      </main>
    </div>
  );
}
