import { Link } from "react-router";
import { useSession } from "../api/queries";
import { Copyright } from "../components/Copyright";
import { Loading } from "../components/ui";
import { useTitle } from "../lib/title";

/** About the public site (docs/adr/0017-hosting-the-demo.md). Change it if you host your own. */
export function PrivacyPage() {
  const session = useSession().data;
  useTitle("Privacy");
  if (!session) return <Loading />;
  const { contact_email, limits } = session;
  return (
    <main className="alone privacy">
      <div>
        <Link to="/about" className="logo">
          <img src="/icon.svg" alt="" width="30" height="30" />
          DocuMind
        </Link>
        <h1>What happens to your data</h1>
        <p>
          Bimbo Lawrence Damitan runs this site to show how DocuMind works. Please do not upload
          anything confidential, or documents about other people.
        </p>

        <h2>What is stored</h2>
        <ul>
          <li>Your email address, and your password in a form that nobody can read.</li>
          <li>
            The text of your documents, cut into passages. The original file is deleted as soon as
            it has been read.
          </li>
          <li>
            Counters, for a minute to a day, that stop anyone from overloading the site. Some use
            your internet address.
          </li>
        </ul>
        <p>
          Your questions and the answers are not stored. The only cookies are the ones that keep you
          signed in and protect the forms. There is no advertising and no tracking.
        </p>

        <h2>Who can see it</h2>
        <p>
          No other visitor can see your documents. The person who runs the site could technically
          look into the database. These companies process data for the site:
        </p>
        <ul>
          <li>
            <strong>Groq</strong> (USA) runs the AI that writes the answers. It receives your
            question and the passages that fit it, only when you ask. With a follow-up it also
            receives up to three earlier questions and answers of the conversation. Groq says that
            it normally does not keep them, but may log them for up to 30 days to look into errors
            or misuse.
          </li>
          <li>
            <strong>Vercel</strong> runs the website, and <strong>Neon</strong> the database, both
            on servers in Frankfurt.
          </li>
          <li>
            <strong>Upstash</strong> keeps the counters.
          </li>
          <li>
            <strong>Google</strong> sends the emails, through Gmail.
          </li>
        </ul>

        <h2>When it is deleted</h2>
        <p>
          {limits.account_days
            ? `Your account and everything in it are deleted ${limits.account_days} days after you made it, or at most one day later. `
            : ""}
          You can also delete single documents, or your whole account with the button next to “Sign
          out”, and they are gone from the site at once. Backups at the database company can keep a
          copy for a short time.
        </p>

        <h2>Questions</h2>
        <p>
          You can ask what is stored about you, and have it corrected or deleted.{" "}
          {contact_email && (
            <>
              Write to <a href={`mailto:${contact_email}`}>{contact_email}</a>.
            </>
          )}
        </p>
        <Copyright />
      </div>
    </main>
  );
}
