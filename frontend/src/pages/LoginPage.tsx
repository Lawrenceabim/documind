import { Link, Navigate, useLocation } from "react-router";
import { useLogin, useSession } from "../api/queries";
import { PasswordField } from "../components/PasswordField";
import { SignInFrame } from "../components/SignInFrame";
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
        <p>Every answer points to the exact words that support it.</p>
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
        <Link to="/forgot-password">Forgot your password?</Link>
      </form>
    </SignInFrame>
  );
}
