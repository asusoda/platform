// The feeds that post jobs and hackathons, and the presets an officer can add.
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

export function feedRoutes(at: At) {
  return {
    [`/api/feeds/${ORG.prefix}/feeds` as const]: { feeds: buildFeeds(at) },
    [`/api/feeds/${ORG.prefix}/presets` as const]: {
      presets: [
        {
          module: 'feeds',
          submodule: 'jobs',
          submodule_key: 'feeds.jobs',
          submodule_title: 'Job alerts',
          key: 'new-grad',
          title: 'New grad roles',
          description: 'New rows in the 2026 new grad list that vanshb03 keeps on GitHub.',
          kind: 'github_jobs',
          config: { repo: 'vanshb03/New-Grad-2026', branch: 'main', path: 'README.md', label: 'New grad', skip_closed: true, max_age_days: 2 },
          every_hours: 3,
          added: false,
        },
      ],
    },
  };
}

export function buildFeeds(at: At) {
  return [
    {
      key: 'internships',
      kind: 'github_jobs',
      config: { repo: 'example-org/summer-internships', label: 'Internship' },
      every_hours: 3,
      enabled: true,
      destination_id: 5,
      webhook_set: true,
      seeded_at: at(-30 * DAY),
      last_run_at: at(-4 * MINUTE),
      last_error: null,
      posted: 186,
    },
    {
      key: 'hackathons',
      kind: 'hackathons',
      config: {},
      every_hours: 24,
      enabled: true,
      destination_id: 5,
      webhook_set: true,
      seeded_at: at(-30 * DAY),
      last_run_at: at(-7 * HOUR),
      last_error: null,
      posted: 41,
    },
    {
      key: 'new-grad',
      kind: 'github_jobs',
      config: { repo: 'example-org/new-grad-roles', label: 'New grad' },
      every_hours: 6,
      enabled: false,
      destination_id: 5,
      webhook_set: true,
      seeded_at: at(-90 * DAY),
      last_run_at: at(-20 * DAY),
      last_error: null,
      posted: 73,
    },
  ];
}
