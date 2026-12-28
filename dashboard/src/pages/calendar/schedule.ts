// When the calendar sync runs: the choices of the form, and what the API stores for each one.
import type { CalendarSettings } from '../../lib/types';

export type ScheduleRequest = { calendar_sync_enabled: boolean; sync_cron?: string | null };

// The schedules an officer can pick. default runs on the server's CALENDAR_SYNC_CRON.
export const PRESETS: { value: string; label: string; cron: string | null }[] = [
  { value: 'default', label: 'Server default', cron: null },
  { value: 'daily', label: 'Daily at 06:00', cron: '0 6 * * *' },
  { value: 'six', label: 'Every 6 hours', cron: '0 */6 * * *' },
  { value: 'custom', label: 'Custom cron', cron: null },
  { value: 'off', label: 'Off', cron: null },
];

// The preset of the saved settings, and the cron the custom field starts with.
export function savedSchedule(saved: CalendarSettings): { schedule: string; cron: string } {
  if (!saved.calendar_sync_enabled) return { schedule: 'off', cron: saved.sync_cron ?? '' };
  if (!saved.sync_cron) return { schedule: 'default', cron: '' };
  const preset = PRESETS.find((preset) => preset.cron === saved.sync_cron);
  return preset ? { schedule: preset.value, cron: '' } : { schedule: 'custom', cron: saved.sync_cron };
}

// The part of a settings request that holds the schedule.
export function buildSchedule(schedule: string, cron: string): ScheduleRequest {
  if (schedule === 'off') return { calendar_sync_enabled: false };
  if (schedule === 'custom') return { calendar_sync_enabled: true, sync_cron: cron.trim() || null };
  const preset = PRESETS.find((preset) => preset.value === schedule);
  return { calendar_sync_enabled: true, sync_cron: preset?.cron ?? null };
}
