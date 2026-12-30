import { Link, Navigate } from "react-router";
import { type Session, useSession, useSignUp } from "../api/queries";
import { SignInFrame } from "../components/SignInFrame";
import { Loading, Problem } from "../components/ui";
import { useTitle } from "../lib/title";

export function SignUpPage() {
  const session = useSession(); // also sets the cookie that the form needs
  const signUp = useSignUp();
  useTitle("Create an account");

  if (session.isPending) return <Loading />;
  if (session.data?.user && !session.data.user.is_demo) return <Navigate to="/" replace />;
  if (session.data && !session.data.sign_up_available) return <Navigate to="/login" replace />;

  if (signUp.data) {
    const { test_inbox } = signUp.data;
    return (
      <SignInFrame title="Check your email">
        <p role="status">
          We sent an email to {signUp.variables}. Open the link in it to choose a password. It works
          for one hour. If it does not arrive, look in the spam folder.
        </p>
        {test_inbox && (
          <p>
            This DocuMind runs on your own computer and does not send real emails yet. The email
            arrives in <a href={test_inbox}>its test inbox</a>.
          </p>
        )}
        <Link to="/login">Back to sign in</Link>
      </SignInFrame>
    );
  }

  return (
    <SignInFrame title="Create an account">
      <p>Upload your own document and ask questions about it. It is free.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          signUp.mutate(String(new FormData(event.currentTarget).get("email")).trim());
        }}
      >
        <label htmlFor="email">Email</label>
        <input id="email" name="email" type="email" required autoComplete="username" />
        <Problem error={signUp.error ?? session.error} />
        <button type="submit" disabled={signUp.isPending}>
          {signUp.isPending ? "Sending the email" : "Email me a link"}
        </button>
        <Link to="/login">I already have an account</Link>
      </form>
      {session.data && <GoodToKnow limits={session.data.limits} />}
    </SignInFrame>
  );
}

function GoodToKnow({ limits }: { limits: Session["limits"] }) {
  return (
    <section className="no-account">
      <h2>Good to know</h2>
      <ul>
        {limits.account_days && (
          <li>Your account and documents are deleted after {limits.account_days} days.</li>
        )}
        <li>Other visitors cannot see your documents.</li>
        <li>
          An outside AI service writes the answers from passages of them, so do not upload anything
          confidential.
        </li>
      </ul>
      <p>
        <Link to="/privacy">What happens to your data</Link>
      </p>
    </section>
  );
}
