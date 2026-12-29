import type { Sheet, Story } from "../scene/stage";
import { searchWords } from "./text";

type Page = { law: "GDPR" | "NIS2"; page: number; article: number; text: string };

/**
 * Parts of two EU laws, word for word, for visitors who have no documents here yet.
 * The files are backend/evaluation/corpus/gdpr.pdf and nis2.pdf, and the page is the one in the file.
 */
export const PAGES: Page[] = [
  {
    law: "GDPR",
    page: 52,
    article: 33,
    text: `Article 33
Notification of a personal data breach to the supervisory authority
1. In the case of a personal data breach, the controller shall without undue delay and, where feasible, not later than 72 hours after having become aware of it, notify the personal data breach to the supervisory authority competent in accordance with Article 55, unless the personal data breach is unlikely to result in a risk to the rights and freedoms of natural persons.`,
  },
  {
    law: "GDPR",
    page: 46,
    article: 22,
    text: `Article 22
Automated individual decision-making, including profiling
1. The data subject shall have the right not to be subject to a decision based solely on automated processing, including profiling, which produces legal effects concerning him or her or similarly significantly affects him or her.
2. Paragraph 1 shall not apply if the decision:
(a) is necessary for entering into, or performance of, a contract between the data subject and a data controller;`,
  },
  {
    law: "NIS2",
    page: 47,
    article: 20,
    text: `Article 20
Governance
1. Member States shall ensure that the management bodies of essential and important entities approve the cybersecurity risk-management measures taken by those entities in order to comply with Article 21, oversee its implementation and can be held liable for infringements by the entities of that Article.`,
  },
  {
    law: "NIS2",
    page: 48,
    article: 21,
    text: `Article 21
Cybersecurity risk-management measures
1. Member States shall ensure that essential and important entities take appropriate and proportionate technical, operational and organisational measures to manage the risks posed to the security of network and information systems which those entities use for their operations or for the provision of their services, and to prevent or minimise the impact of incidents on recipients of their services and on other services.`,
  },
  {
    law: "NIS2",
    page: 50,
    article: 23,
    text: `4. Member States shall ensure that, for the purpose of notification under paragraph 1, the entities concerned submit to the CSIRT or, where applicable, the competent authority:
(a) without undue delay and in any event within 24 hours of becoming aware of the significant incident, an early warning, which, where applicable, shall indicate whether the significant incident is suspected of being caused by unlawful or malicious acts or could have a cross-border impact;`,
  },
];

const SHEETS: Sheet[] = PAGES.map(({ law, page, article, text }) => ({
  key: `${law} ${article}`,
  name: `${law.toLowerCase()}.pdf`,
  place: `Page ${page}, Article ${article}`,
  text,
  headings: text.startsWith("Article") ? text.split("\n").slice(0, 2) : [],
}));

export type Example = {
  question: string;
  answer: string;
  from: string;
  story: Story;
  search: Story;
};

function example(run: number, question: string, answer: string, quote = ""): Example {
  const sheet = PAGES.findIndex(({ text }) => quote && text.includes(quote));
  const page = PAGES[sheet];
  const words = searchWords(question).join(" ");
  const search: Story = { sheets: [], run, words }; // one search, without pages
  if (!page) {
    const from = "Neither law names an antivirus product, so there is no quote to show.";
    return { question, answer, from, search, story: { sheets: SHEETS, run, words } };
  }
  return {
    question,
    answer,
    from: `Quote found in Article ${page.article} of the ${page.law}, on page ${page.page}.`,
    search,
    story: { sheets: SHEETS, run, words, proof: { sheet, quote } },
  };
}

export const EXAMPLES = [
  example(
    1,
    "How fast must a breach be reported?",
    "Within 72 hours of finding out, unless it is unlikely to put people at risk.",
    "not later than 72 hours after having become aware of it",
  ),
  example(
    2,
    "Can AI alone reject a job applicant?",
    "Usually not. People have a right to more than an automated decision, with a few exceptions.",
    "the right not to be subject to a decision based solely on automated processing",
  ),
  example(
    3,
    "Are bosses liable for weak security?",
    "They can be, if they manage an organisation that the NIS2 rules cover.",
    "can be held liable for infringements by the entities of that Article",
  ),
  example(
    4,
    "Which antivirus is required?",
    "I don't know. I could not find the answer in these documents.",
  ),
] as const;
