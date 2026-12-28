// The Calendar requests: the settings of the sync, the events in Notion, a sync run, and a new Google calendar.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { CalendarEvent, CalendarSettings } from '../../lib/types';
import type { ScheduleRequest } from './schedule';

// What the API takes to save the settings. null clears an id.
export type CalendarRequest = ScheduleRequest & { notion_database_id: string | null; google_calendar_id: string | null };

const settingsPath = (orgId: number | undefined) => `/api/organizations/${orgId}/calendar`;
const settingsKey = (orgId: number | undefined) => ['calendar-settings', orgId];
const calendarPath = (prefix: string) => `/api/calendar/${prefix}`;

// orgId is undefined until the list of orgs loads.
export function useCalendarSettings(orgId: number | undefined) {
  return useQuery({
    queryKey: settingsKey(orgId),
    queryFn: () => api<CalendarSettings>(settingsPath(orgId)),
    enabled: orgId !== undefined,
  });
}

// The events of the Notion database. databaseId is null until an officer sets it, and nothing loads then.
export function useCalendarEvents(prefix: string, databaseId: string | null) {
  return useQuery({
    queryKey: ['calendar-events', prefix, databaseId],
    queryFn: () => api<{ events: CalendarEvent[]; total_events: number }>(`${calendarPath(prefix)}/events`),
    enabled: Boolean(databaseId),
    retry: false,
  });
}

export function useSaveCalendar(orgId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (request: CalendarRequest) => send(settingsPath(orgId), 'PUT', request),
    onSuccess: () => client.invalidateQueries({ queryKey: settingsKey(orgId) }),
  });
}

// Makes a Google calendar with the org's service account and saves its id.
export function useCreateCalendar(prefix: string, orgId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send<{ calendar_id: string }>(`${calendarPath(prefix)}/setup`, 'POST', {}),
    onSuccess: () => client.invalidateQueries({ queryKey: settingsKey(orgId) }),
  });
}

// Runs a sync now. A failed sync changes the settings too, because they hold the last error.
export function useSyncCalendar(prefix: string, orgId: number | undefined) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send<{ message?: string }>(`${calendarPath(prefix)}/sync`, 'POST', {}),
    onSettled: () => {
      client.invalidateQueries({ queryKey: settingsKey(orgId) });
      client.invalidateQueries({ queryKey: ['calendar-events', prefix] });
    },
  });
}
