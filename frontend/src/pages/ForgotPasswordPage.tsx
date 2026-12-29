import { Link, useLocation } from "react-router";
import { useForgotPassword, useSession } from "../api/queries";
import { SignInFrame } from "../components/SignInFrame";
import { Problem } from "../components/ui";
import { useTitle } from "../lib/title";

export function ForgotPasswordPage() {
  const session = useSession(); // also sets the cookie that the form needs
  const { state } = useLocation(); // where to go after signing in
  const forgot = useForgotPassword();
  useTitle("Forgot password");

  if (forgot.data) {
    const { test_inbox } = forgot.data;
    return (
      <SignInFrame title="Check your email">
        <p role="status">
          If {forgot.variables} has an account, a link for choosing a new password is on its way. It
          works for one hour.
        </p>
        {test_inbox && (
          <p>
            This DocuMind runs on your own computer and does not send real emails yet. The email
            arrives in <a href={test_inbox}>its test inbox</a>.
          </p>
        )}
        <Link to="/login" state={state}>
          Back to sign in
        </Link>
      </SignInFrame>
    );
  }

  return (
    <SignInFrame title="Forgot your password?">
      <p>Enter your email, and we send you a link for choosing a new one.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          forgot.mutate(String(new FormData(event.currentTarget).get("email")).trim());
        }}
      >
        <label htmlFor="email">Email</label>
        <input id="email" name="email" type="email" required autoComplete="username" />
        <Problem error={forgot.error ?? session.error} />
        <button type="submit" disabled={forgot.isPending || session.isPending}>
          {forgot.isPending ? "Sending" : "Send the link"}
        </button>
        <Link to="/login" state={state}>
          Back to sign in
        </Link>
      </form>
    </SignInFrame>
  );
}
