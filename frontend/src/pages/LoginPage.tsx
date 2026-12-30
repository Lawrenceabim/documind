import { Link, Navigate, useLocation } from "react-router";
import { useLogin, useSession } from "../api/queries";
import { PasswordField } from "../components/PasswordField";
import { SignInFrame } from "../components/SignInFrame";
import { TryDemo } from "../components/TryDemo";
import { Problem } from "../components/ui";
import { useTitle } from "../lib/title";

export function LoginPage() {
  const session = useSession();
  const login = useLogin();
  const { state } = useLocation();
  useTitle("Sign in");

  if (session.data?.user) return <Navigate to={state?.from ?? "/"} replace />;

  return (
    <SignInFrame title="Sign in to DocuMind">
      {state?.passwordChanged ? (
        <p role="status">Your password is changed. Sign in with the new one.</p>
      ) : (
        <p>
          Upload your documents and ask questions about them. DocuMind answers with the exact quote
          that proves it, or says that it does not know.{" "}
          <Link to="/" state={state}>
            See how it works
          </Link>
        </p>
      )}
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
        <PasswordField label="Password" autoComplete="current-password" />
        <Problem error={login.error ?? session.error} />
        <button type="submit" disabled={login.isPending}>
          {login.isPending ? "Signing in" : "Sign in"}
        </button>
        <Link to="/forgot-password" state={state}>
          Forgot your password?
        </Link>
      </form>
      {session.data && (
        <section className="no-account">
          <h2>No account yet?</h2>
          {session.data.sign_up_available ? (
            <p>
              <Link to="/sign-up">Create one</Link> to upload your own document, or look around
              first.
            </p>
          ) : (
            <p>There is no public sign-up. The person who runs this site creates the accounts.</p>
          )}
          {session.data.demo_available && <TryDemo />}
        </section>
      )}
    </SignInFrame>
  );
}
