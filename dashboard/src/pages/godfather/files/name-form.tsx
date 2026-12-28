// A one-field form for the name of a new folder or a new name.
import { type FormEvent, useState } from 'react';
import { Button, ErrorNote, Input } from '../../../components/ui';

export function NameForm({
  label,
  action,
  initial = '',
  isPending,
  error,
  onSubmit,
  onCancel,
}: {
  label: string;
  action: string;
  initial?: string;
  isPending: boolean;
  error: unknown;
  onSubmit: (name: string) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial);
  const isValid = Boolean(name.trim()) && !name.includes('/') && name !== '.' && name !== '..';
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (isValid) onSubmit(name.trim());
  };
  return (
    <form className="flex flex-wrap items-center gap-2 border-b border-line bg-panel-2/40 px-3 py-2.5" onSubmit={submit}>
      <Input
        autoFocus
        aria-label={label}
        placeholder={label}
        value={name}
        onChange={(event) => setName(event.target.value)}
        className="h-8 min-w-40 flex-1 font-mono text-xs"
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            event.preventDefault();
            event.stopPropagation();
            onCancel();
          }
        }}
      />
      <Button variant="primary" disabled={!isValid || isPending}>
        {action}
      </Button>
      <Button type="button" variant="ghost" onClick={onCancel}>
        Cancel
      </Button>
      {error ? (
        <div className="w-full">
          <ErrorNote error={error} />
        </div>
      ) : null}
    </form>
  );
}
