// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import type { CalendarSettings } from '../../lib/types';
import { buildSchedule, savedSchedule } from './schedule';
import { SyncProblem } from './settings-card';

afterEach(cleanup);

const settings = (overrides: Partial<CalendarSettings>): CalendarSettings => ({
  notion_database_id: 'db',
  google_calendar_id: null,
  calendar_sync_enabled: true,
  last_sync_at: null,
  sync_cron: null,
  default_sync_cron: '0 6 * * *',
  last_attempt_at: null,
  last_error: null,
  missing_properties: [],
  ...overrides,
});

describe('calendar schedule', () => {
  it('picks the preset of the saved settings', () => {
    expect(savedSchedule(settings({}))).toEqual({ schedule: 'default', cron: '' });
    expect(savedSchedule(settings({ sync_cron: '0 */6 * * *' }))).toEqual({ schedule: 'six', cron: '' });
    expect(savedSchedule(settings({ sync_cron: '15 8 * * 1' }))).toEqual({ schedule: 'custom', cron: '15 8 * * 1' });
    expect(savedSchedule(settings({ calendar_sync_enabled: false }))).toEqual({ schedule: 'off', cron: '' });
  });

  it('sends the switch and the cron of each choice', () => {
    expect(buildSchedule('off', '')).toEqual({ calendar_sync_enabled: false });
    expect(buildSchedule('default', '')).toEqual({ calendar_sync_enabled: true, sync_cron: null });
    expect(buildSchedule('daily', '')).toEqual({ calendar_sync_enabled: true, sync_cron: '0 6 * * *' });
    expect(buildSchedule('custom', ' 15 8 * * 1 ')).toEqual({ calendar_sync_enabled: true, sync_cron: '15 8 * * 1' });
  });

  it('shows the last error and the missing Notion properties', () => {
    render(<SyncProblem saved={settings({ last_error: 'The Notion database is missing Date (date)', missing_properties: ['Date (date)'] })} />);
    expect(screen.getByRole('alert').textContent).toContain('The Notion database is missing Date (date)');
    expect(screen.getByText('Date (date)')).toBeTruthy();
  });
});
