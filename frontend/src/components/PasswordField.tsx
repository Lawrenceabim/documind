import { useId, useState } from "react";

type Props = {
  label: string;
  autoComplete: "current-password" | "new-password";
  minLength?: number;
};

/** A password box with an eye button that shows what is typed. */
export function PasswordField({ label, autoComplete, minLength }: Props) {
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <div className="password">
        <input
          id={id}
          name="password"
          type={shown ? "text" : "password"}
          required
          minLength={minLength}
          autoComplete={autoComplete}
          // Shown as text, a password must not be corrected or sent to a spelling service.
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
        <button
          type="button"
          className="quiet"
          aria-label={shown ? "Hide password" : "Show password"}
          title={shown ? "Hide password" : "Show password"}
          aria-controls={id}
          onClick={() => setShown(!shown)}
        >
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
            <circle cx="12" cy="12" r="3" />
            {shown && <path d="m4 4 16 16" />}
          </svg>
        </button>
      </div>
    </>
  );
}
