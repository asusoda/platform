// Times relative to now, so the dashboard shows "2h ago" and "in 3d" on any day.

export const MINUTE = 60_000;
export const HOUR = 60 * MINUTE;
export const DAY = 24 * HOUR;

// at(-2 * HOUR) is the ISO time of two hours before now.
export type At = (offset: number) => string;

export const clock = (now: number): At => (offset) => new Date(now + offset).toISOString();
