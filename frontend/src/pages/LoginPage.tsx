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
        <figure>
          <p className="login-question">What is the hotel limit in Zurich?</p>
          <p className="login-answer">
            190 euros a night. <span className="cite">1</span>
          </p>
          <div className="login-source">
            <span>travel-policy.pdf</span>
            <span>Page 2, Hotels</span>
            <p>
              The company pays up to 140 euros a night for a hotel, breakfast included. In London,
              Paris and <mark>Zurich the limit is 190 euros.</mark>
            </p>
          </div>
        </figure>
      </section>
      <main>
        <h1>Sign in to DocuMind</h1>
        <p>Every answer points to the exact words that support it.</p>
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
