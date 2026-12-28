// The events of the Notion database that did not end yet, the next one first.
import { CalendarDays } from 'lucide-react';
import { Card, CardHeader, EmptyState, ListBody, Table, Td, Th, Tr } from '../../components/ui';
import { when } from '../../lib/format';
import type { CalendarEvent } from '../../lib/types';
import { useCalendarEvents } from './use-calendar';

export function UpcomingEvents({ prefix, databaseId }: { prefix: string; databaseId: string | null }) {
  const events = useCalendarEvents(prefix, databaseId);
  const upcoming = listUpcoming(events.data?.events ?? []);
  return (
    <Card>
      <CardHeader title="Upcoming events" />
      {databaseId ? (
        <ListBody
          error={events.error}
          loading={events.isLoading}
          isEmpty={!upcoming.length}
          empty={
            <EmptyState icon={CalendarDays} title="No upcoming events">
              Events from the Notion database show here.
            </EmptyState>
          }
        >
          <EventTable events={upcoming} />
        </ListBody>
      ) : (
        <EmptyState icon={CalendarDays} title="No Notion database">
          Set the Notion database ID to see events.
        </EmptyState>
      )}
    </Card>
  );
}

function EventTable({ events }: { events: CalendarEvent[] }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Event</Th>
          <Th className="text-right sm:text-left">Starts</Th>
          <Th className="hidden md:table-cell">Location</Th>
        </tr>
      </thead>
      <tbody>
        {events.map((event) => (
          <Tr key={event.id}>
            <Td className="w-full max-w-0">
              <div className="truncate font-medium">{event.title}</div>
              {event.location ? <div className="truncate text-xs text-muted md:hidden">{event.location}</div> : null}
            </Td>
            <Td className="text-right text-xs whitespace-nowrap text-muted tabular-nums sm:text-left">{startLabel(event.start)}</Td>
            <Td className="hidden max-w-56 truncate text-muted md:table-cell">{event.location ?? ''}</Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

function listUpcoming(events: CalendarEvent[]): CalendarEvent[] {
  const now = Date.now();
  return events.filter((event) => isUpcoming(event, now)).sort((first, second) => first.start.localeCompare(second.start));
}

// a day with no time is the classic trap. new Date("2026-10-08") is midnight in UTC, and in arizona thats still
// october 7. so split it by hand and build a local date.
const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

// An event start as a short local date, with the time when the event has one.
function startLabel(start: string): string {
  if (!DATE_ONLY.test(start)) return when(start);
  const [year, month, day] = start.split('-').map(Number);
  return new Date(year, month - 1, day).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' });
}

// Whether an event ends now or later. A date with no time counts until the end of that day.
function isUpcoming(event: CalendarEvent, now: number): boolean {
  const last = event.end ?? event.start;
  const endsAt = new Date(DATE_ONLY.test(last) ? `${last}T23:59:59` : last).getTime();
  return Number.isNaN(endsAt) || endsAt >= now;
}
