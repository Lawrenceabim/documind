import { Navigate, useLocation } from "react-router";
import { useLogin, useSession } from "../api/queries";
import { Problem } from "../components/ui";

export function LoginPage() {
  const session = useSession();
  const login = useLogin();
  const { state } = useLocation();

  if (session.data?.user) return <Navigate to={state?.from ?? "/"} replace />;

  return (
    <div className="login">
      <section className="login-picture" aria-hidden="true">
        <div className="sheet">
          <i />
          <i />
          <p>
            In London, Paris and Zurich <mark>the limit is 190 euros</mark>.
          </p>
          <i />
          <i />
          <span>Travel policy, page 2</span>
        </div>
      </section>
      <main>
        <p className="logo">DocuMind</p>
        <h1>Answers from your documents, with the source</h1>
        <form
          action={(form) =>
            login.mutate({
              email: String(form.get("email")).trim(),
              password: String(form.get("password")),
            })
          }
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
      </main>
    </div>
  );
}
