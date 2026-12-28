// One destination: its events, its last message or error, and its switch and buttons.
import { Pencil, Send } from 'lucide-react';
import { Badge, BusyIcon, Button, cx, DeleteButton, Dot, ErrorNote, Mono, Switch } from '../../components/ui';
import { type Tone, timeAgo } from '../../lib/format';
import type { AlertTest, Destination } from '../../lib/types';
import { useDestinationActions } from './use-alerts';

type RowProps = { prefix: string; destination: Destination; eventLabels: Map<string, string>; onEdit: () => void };

export function DestinationRow({ prefix, destination, eventLabels, onEdit }: RowProps) {
  const { toggle, test, remove, error } = useDestinationActions(prefix, destination);
  const { name, events } = destination;
  return (
    <div className="border-b border-line px-4 py-3 last:border-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Dot tone={destinationTone(destination)} />
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 flex-wrap items-center gap-2 text-sm font-medium">
            <span className="truncate">{name}</span>
            <Badge>{destination.kind === 'discord' ? 'Discord' : destination.kind}</Badge>
            <Mono className="hidden text-xs font-normal text-muted sm:inline">{destination.url_hint}</Mono>
          </div>
          <div className="mt-1 truncate text-xs text-muted" title={events.map((key) => eventLabels.get(key) ?? key).join(', ')}>
            {eventCount(events.length)} · <LastMessage destination={destination} />
          </div>
        </div>
        <div className="flex items-center gap-1">
          <Switch checked={destination.enabled} onChange={() => toggle.mutate()} label={`Destination ${name} on`} disabled={toggle.isPending} />
          <Button variant="ghost" size="icon" title="Send test" aria-label={`Send a test to ${name}`} disabled={test.isPending} onClick={() => test.mutate()}>
            <BusyIcon isBusy={test.isPending} icon={Send} />
          </Button>
          <Button variant="ghost" size="icon" title="Edit" aria-label={`Edit ${name}`} onClick={onEdit}>
            <Pencil className="size-4" />
          </Button>
          <DeleteButton label={`Delete ${name}`} question={`Delete destination ${name}?`} onDelete={() => remove.mutate()} />
        </div>
      </div>
      {test.data ? <TestResult result={test.data} /> : null}
      {error ? (
        <div className="mt-2">
          <ErrorNote error={error} />
        </div>
      ) : null}
    </div>
  );
}

function LastMessage({ destination }: { destination: Destination }) {
  if (destination.last_error) return <span className="text-bad">{destination.last_error}</span>;
  if (destination.last_sent_at) return `last message ${timeAgo(destination.last_sent_at)}`;
  return 'no messages yet';
}

function TestResult({ result }: { result: AlertTest }) {
  return (
    <div className={cx('mt-2 animate-in rounded-md px-3 py-2 text-xs', result.ok ? 'bg-ok/10 text-ok' : 'bg-bad/10 text-bad')} role="status">
      {result.message}
    </div>
  );
}

function destinationTone(destination: Destination): Tone {
  if (!destination.enabled) return 'muted';
  return destination.last_error ? 'bad' : 'ok';
}

function eventCount(events: number): string {
  if (events === 0) return 'No events';
  return events === 1 ? '1 event' : `${events} events`;
}
