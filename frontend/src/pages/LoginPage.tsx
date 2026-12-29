import { Link, Navigate, useLocation } from "react-router";
import { useLogin, useSession } from "../api/queries";
import { Copyright } from "../components/Copyright";
import { Scene } from "../components/Scene";
import { Problem } from "../components/ui";
import { EXAMPLES } from "../lib/example";
import { useTitle } from "../lib/title";

export function LoginPage() {
  const session = useSession();
  const login = useLogin();
  const { state } = useLocation();
  useTitle("Sign in");

  if (session.data?.user) return <Navigate to={state?.from ?? "/"} replace />;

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
        <h1>Sign in to DocuMind</h1>
        <p>
          Upload your documents and ask questions about them. DocuMind answers with the exact quote
          that proves it, or says that it does not know.{" "}
          <Link to="/" state={state}>
            See how it works
          </Link>
        </p>
        <form
          // Not `action`, which would empty the form after a wrong password.
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            login.mutate({
              email: String(form.get("email")).trim(),
              password: String(form.get("password")),
            });
          }}
        >
          <label htmlFor="email">Email</label>
          <input id="email" name="email" type="email" required autoComplete="username" />
          <label htmlFor="password">Password</label>
          <input
            id="password"
            name="password"
            type="password"
            required
            autoComplete="current-password"
          />
          <Problem error={login.error ?? session.error} />
          <button type="submit" disabled={login.isPending}>
            {login.isPending ? "Signing in" : "Sign in"}
          </button>
        </form>
        <Copyright />
      </main>
    </div>
  );
}
