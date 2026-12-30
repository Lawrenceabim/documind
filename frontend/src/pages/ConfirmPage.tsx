import { Link, useLocation, useNavigate } from "react-router";
import { useConfirmSignUp, useSession } from "../api/queries";
import { PasswordField } from "../components/PasswordField";
import { SignInFrame } from "../components/SignInFrame";
import { Problem } from "../components/ui";
import { useTitle } from "../lib/title";

/** Opened from the link in the email. The token is after the #, which no server gets to see. */
export function ConfirmPage() {
  const token = useLocation().hash.slice(1);
  const session = useSession(); // also sets the cookie that the form needs
  const navigate = useNavigate();
  const confirm = useConfirmSignUp();
  useTitle("Choose a password");

  return (
    <SignInFrame title="Choose a password">
      <p>Your email is confirmed. Use at least 8 characters, and not only numbers.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const password = String(new FormData(event.currentTarget).get("password"));
          confirm.mutate(
            { token, password },
            { onSuccess: () => navigate("/", { replace: true }) },
          );
        }}
      >
        <PasswordField label="Password" autoComplete="new-password" minLength={8} />
        <Problem error={confirm.error ?? session.error} />
        <button type="submit" disabled={confirm.isPending || session.isPending}>
          {confirm.isPending ? "Creating your account" : "Create my account"}
        </button>
        <Link to="/sign-up">Ask for a new link</Link>
      </form>
    </SignInFrame>
  );
}
