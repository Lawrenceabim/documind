import type { Sheet, Story } from "../scene/stage";
import { searchWords } from "./text";

/** The travel policy of a made-up company, for visitors who have no documents here yet. */
const POLICY: [string, string][] = [
  [
    "Booking a trip",
    `Booking a trip
Book every trip through the travel desk at least ten days before you leave. Your manager approves the trip before anything is booked. Trips booked without approval are not paid back.

Trains and flights
Take the train for any journey under five hours. Flights are booked in economy class. Business class is only allowed when a flight lasts longer than eight hours.

Changes
Tell the travel desk about any change as soon as you know it. The company pays the fee when the reason is work.`,
  ],
  [
    "Hotels",
    `Hotels
The company pays up to 140 euros a night for a hotel, breakfast included. In London, Paris and Zurich the limit is 190 euros. If no room is free at this price, ask the travel desk before you book.

Meals
You can spend up to 45 euros a day on food and drinks. Alcohol is never paid for by the company. Keep the receipt for every meal above 10 euros.

Guests
Meals with customers are paid in full. Write the names of the guests and their company on the back of the receipt.`,
  ],
  [
    "Local travel",
    `Local travel
Use buses, trams and trains in the city. Take a taxi when you carry heavy equipment, when you arrive after 22:00, or when two or more colleagues share it.

Your own car
The company pays 30 cents for each kilometre in your own car. Parking is paid back with a receipt. Fines are never paid back.

Rental cars
Rent a small or medium car. Fill the tank before you return it, because the rental company charges more for fuel.`,
  ],
  [
    "Expenses",
    `Expenses
Send your expenses within 30 days after the trip. Add a photo of each receipt. The finance team pays them back with your next salary.

Lost receipts
If you lose a receipt, write a short note that says what you bought, when, and why. Your manager signs the note.

Company card
Do not use the company card for private purchases. If it happens by mistake, tell the finance team on the same day.`,
  ],
  [
    "Safety",
    `Safety
Everyone who travels for work is insured by the company. The insurance covers illness, accidents and lost luggage. Carry the insurance card with you.

In an emergency
Call the local emergency number first, then the travel desk. It answers day and night.

Laptops and data
Never leave your laptop in a car. Report a lost device within one hour.`,
  ],
];

const SHEETS: Sheet[] = POLICY.map(([title, text], index) => ({
  key: title,
  name: "travel-policy.pdf",
  place: `Page ${index + 1}, ${title}`,
  text,
  // In this text only headings have no full stop.
  headings: text.split("\n").filter((line) => line && !line.endsWith(".")),
}));

export type Example = {
  question: string;
  answer: string;
  from: string;
  story: Story;
  search: Story;
};

function example(run: number, question: string, answer: string, quote = ""): Example {
  const sheet = SHEETS.findIndex(({ text }) => quote && text.includes(quote));
  const page = SHEETS[sheet];
  const words = searchWords(question).join(" ");
  const search: Story = { sheets: [], run, words }; // one search, without pages
  if (!page) {
    const from = "The policy says nothing about dogs, so there is no quote to show.";
    return { question, answer, from, search, story: { sheets: SHEETS, run, words } };
  }
  const start = page.text.indexOf(quote);
  return {
    question,
    answer,
    from: `Quote found on page ${sheet + 1}, characters ${start + 1} to ${start + quote.length}.`,
    search,
    story: { sheets: SHEETS, run, words, proof: { sheet, quote } },
  };
}

export const EXAMPLES = [
  example(
    1,
    "What is the hotel limit in Zurich?",
    "The limit in Zurich is 190 euros a night.",
    "In London, Paris and Zurich the limit is 190 euros.",
  ),
  example(
    2,
    "Can I fly business class?",
    "Only when the flight lasts longer than eight hours.",
    "Business class is only allowed when a flight lasts longer than eight hours.",
  ),
  example(
    3,
    "Can I bring my dog?",
    "I don't know. I could not find the answer in these documents.",
  ),
] as const;
