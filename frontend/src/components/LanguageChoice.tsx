import { useState } from "react";
import type { AnswerLanguage } from "../api/answers";

// The type check fails when this list and the one in the API differ.
const LANGUAGES: Record<AnswerLanguage, string> = {
  en: "English",
  de: "German",
  pt: "Portuguese",
  fr: "French",
  es: "Spanish",
  it: "Italian",
  nl: "Dutch",
  pl: "Polish",
  tr: "Turkish",
};

const SAVED = "documind.answer-language";

export function asLanguage(value: unknown): AnswerLanguage | undefined {
  return Object.keys(LANGUAGES).find((code): code is AnswerLanguage => code === value);
}

/** The language of the next answers. The browser remembers it. */
export function LanguageChoice() {
  const [language, setLanguage] = useState(() => asLanguage(localStorage.getItem(SAVED)) ?? "");
  return (
    <select
      id="answer-language"
      name="language"
      value={language}
      onChange={({ target }) => {
        localStorage.setItem(SAVED, target.value);
        setLanguage(asLanguage(target.value) ?? "");
      }}
    >
      <option value="">Automatic</option>
      {Object.entries(LANGUAGES).map(([code, name]) => (
        <option key={code} value={code}>
          {name}
        </option>
      ))}
    </select>
  );
}
