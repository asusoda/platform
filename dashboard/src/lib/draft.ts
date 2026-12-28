// The values of a form while the officer types, before anything is saved.
import { type Dispatch, type SetStateAction, useState } from 'react';

// What a text field, a select or a textarea hands to onChange.
type FieldEvent = { target: { value: string } };

export type Form<T> = {
  draft: T;
  setDraft: Dispatch<SetStateAction<T>>;
  // set('name') is the onChange of the field that edits draft.name.
  set: (key: keyof T) => (event: FieldEvent) => void;
  // set for an id that people paste. A space before or after it goes away.
  setTrimmed: (key: keyof T) => (event: FieldEvent) => void;
};

export function useDraft<T extends object>(initial: T | (() => T)): Form<T> {
  const [draft, setDraft] = useState<T>(initial);
  const set = (key: keyof T) => (event: FieldEvent) => setDraft({ ...draft, [key]: event.target.value });
  const setTrimmed = (key: keyof T) => (event: FieldEvent) => setDraft({ ...draft, [key]: event.target.value.trim() });
  return { draft, setDraft, set, setTrimmed };
}
