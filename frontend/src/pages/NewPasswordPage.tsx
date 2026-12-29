import { Link, useLocation, useNavigate } from "react-router";
import { useNewPassword } from "../api/queries";
import { PasswordField } from "../components/PasswordField";
import { SignInFrame } from "../components/SignInFrame";
import { Problem } from "../components/ui";
import { useTitle } from "../lib/title";

/** Opened from the link in the email. The token is after the #, which no server gets to see. */
export function NewPasswordPage() {
  const token = useLocation().hash.slice(1);
  const navigate = useNavigate();
  const change = useNewPassword();
  useTitle("New password");

  return (
    <SignInFrame title="Choose a new password">
      <p>Use at least 8 characters, and not only numbers.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const password = String(new FormData(event.currentTarget).get("password"));
          change.mutate(
            { token, password },
            {
              onSuccess: () =>
                navigate("/login", { replace: true, state: { passwordChanged: true } }),
            },
          );
        }}
      >
        <PasswordField label="New password" autoComplete="new-password" minLength={8} />
        <Problem error={change.error} />
        <button type="submit" disabled={change.isPending}>
          {change.isPending ? "Saving" : "Save the new password"}
        </button>
        <Link to="/forgot-password">Ask for a new link</Link>
      </form>
    </SignInFrame>
  );
}
