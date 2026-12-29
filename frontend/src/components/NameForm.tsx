import type { UseMutationResult } from "@tanstack/react-query";
import { useId } from "react";
import { Problem } from "./ui";

type Props<T> = {
  label: string;
  button: string;
  create: UseMutationResult<T, Error, string>;
  onCreated: (item: T) => void;
};

/** One field that creates something with a name: an organisation or a knowledge base. */
export function NameForm<T>({ label, button, create, onCreated }: Props<T>) {
  const id = useId();

  async function submit(form: FormData) {
    // Waiting here still works when the new item makes this form disappear. The callbacks
    // of `mutate` would not run then.
    const item = await create.mutateAsync(String(form.get("name")).trim()).catch(() => null);
    if (item) onCreated(item);
  }

  return (
    <form
      className="name-form"
      onSubmit={(event) => {
        event.preventDefault(); // keeps the name when the server says no
        submit(new FormData(event.currentTarget));
      }}
    >
      <label htmlFor={id}>{label}</label>
      <div className="field-row">
        <input id={id} name="name" required maxLength={120} autoComplete="off" />
        <button type="submit" disabled={create.isPending}>
          {button}
        </button>
      </div>
      <Problem error={create.error} />
    </form>
  );
}
