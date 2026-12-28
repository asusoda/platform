// The knowledge of the org: its sources, crawls, settings, runs and a test search.
import { ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

interface Crawl {
  fetch_every_hours: number;
  extractor: string | null;
  enabled: boolean;
  last_attempt_at: string;
  last_error: string | null;
}

export interface Source {
  id: string;
  key: string;
  url: string | null;
  title: string | null;
  category: string;
  public: boolean;
  version_id: string | null;
  content_hash: string | null;
  embedding_model: string;
  chunk_count: number;
  fetched_at: string | null;
  updated_at: string;
  crawl: Crawl | null;
}

interface KnowledgeRun {
  id: number;
  source_key: string;
  kind: string;
  started_at: string;
  duration_ms: number;
  changed: boolean;
  chunks: number | null;
  error: string | null;
}

const TUNING = { chunk_chars: 300, chunk_overlap: 0, mode: 'hybrid', top_k: 8, window: 0, max_distance: 0.6, rrf_k: 60 };
const KNOWLEDGE_SETTINGS = {
  settings: { ...TUNING, chunk_chars: 600, chunk_overlap: 60, window: 1 },
  defaults: TUNING,
  embeddings: {
    configured: true,
    model: 'Qwen3-Embedding-0.6B',
    status: { model: 'Qwen3-Embedding-0.6B', passages: 1840, embedded: 1612, stale: 228, models: [] },
  },
};

export function knowledgeRoutes(at: At) {
  const sources = buildSources(at);
  return {
    [`/api/dashboard/${ORG.prefix}/knowledge/sources` as const]: { sources, can_publish: false },
    [`/api/dashboard/${ORG.prefix}/knowledge/search` as const]: buildSearch(at),
    [`/api/dashboard/${ORG.prefix}/knowledge/sources/club/build-nights` as const]: buildSourceText(sources[0]),
    [`/api/dashboard/${ORG.prefix}/knowledge/settings` as const]: KNOWLEDGE_SETTINGS,
    [`/api/dashboard/${ORG.prefix}/knowledge/runs` as const]: { runs: buildRuns(at) },
  };
}

export function buildSources(at: At): Source[] {
  const crawl = (hours: number, offset: number, rest: Partial<Crawl> = {}): Crawl => ({
    fetch_every_hours: hours,
    extractor: null,
    enabled: true,
    last_attempt_at: at(offset),
    last_error: null,
    ...rest,
  });

  const source = (
    id: number,
    key: string,
    category: string,
    chunks: number,
    offset: number | null,
    rest: Partial<Source> = {},
  ): Source => ({
    id: `00000000-0000-4000-8000-0000000000${String(id).padStart(2, '0')}`,
    key,
    url: null,
    title: null,
    category,
    public: false,
    version_id: null,
    content_hash: null,
    embedding_model: 'nomic-embed-text-v1.5',
    chunk_count: chunks,
    fetched_at: offset === null ? null : at(offset),
    updated_at: at(offset ?? -DAY),
    crawl: null,
    ...rest,
  });

  return [
    source(1, 'club/build-nights', 'club', 18, -3 * HOUR, {
      url: 'https://robotics.example.org/build-nights',
      title: 'Build nights',
      crawl: crawl(6, -3 * HOUR),
    }),
    source(2, 'club/faq', 'club', 42, -20 * HOUR, {
      url: 'https://robotics.example.org/faq',
      title: 'Club FAQ',
      crawl: crawl(24, -20 * HOUR),
    }),
    source(3, 'competition/rules-2026', 'competition', 236, -2 * DAY, {
      url: 'https://competition.example.org/2026/game-manual',
      title: 'Game manual 2026',
      crawl: crawl(24, -40 * MINUTE, { last_error: 'The page answered 503 Service Unavailable' }),
    }),
    source(4, 'competition/team-roster', 'competition', 9, -5 * DAY, {
      title: 'Team roster',
    }),
    source(5, 'docs/onboarding', 'docs', 64, -9 * DAY, { title: 'New member onboarding' }),
    source(7, 'upload/sponsor-packet.pdf', 'documents', 31, -6 * HOUR, { title: 'sponsor-packet.pdf' }),
    source(6, 'docs/safety', 'docs', 27, -14 * DAY, {
      url: 'https://robotics.example.org/safety',
      title: 'Shop safety rules',
      crawl: crawl(168, -14 * DAY, { enabled: false }),
    }),
  ];
}

function buildRuns(at: At): KnowledgeRun[] {
  const run = (
    id: number,
    key: string,
    kind: string,
    offset: number,
    rest: Partial<KnowledgeRun> = {},
  ): KnowledgeRun => ({
    id,
    source_key: key,
    kind,
    started_at: at(offset),
    duration_ms: kind === 'upload' ? 2400 : 900,
    changed: false,
    chunks: 18,
    error: null,
    ...rest,
  });
  return [
    run(9, 'club/build-nights', 'crawl', -3 * HOUR, { changed: true }),
    run(8, 'competition/rules-2026', 'crawl', -40 * MINUTE - 3 * HOUR, {
      chunks: null,
      error: 'The page answered 503 Service Unavailable',
    }),
    run(7, 'upload/sponsor-packet.pdf', 'upload', -6 * HOUR, { changed: true, chunks: 31 }),
    run(6, 'upload/scan.pdf', 'upload', -6 * HOUR, {
      chunks: null,
      error: 'The PDF has no text layer. A scanned PDF needs text recognition first',
    }),
    run(5, 'club/faq', 'crawl', -20 * HOUR, { chunks: 42 }),
    run(4, 'docs/onboarding', 'upload', -9 * DAY, { changed: true, chunks: 64 }),
  ];
}

function buildSearch(at: At) {
  return {
    dense: true,
    results: [
      {
        chunk_id: 'c1',
        source_key: 'club/build-nights',
        title: 'Build nights',
        url: 'https://robotics.example.org/build-nights',
        category: 'club',
        public: false,
        content: 'Build nights run every Tuesday and Thursday from 6 to 9 pm in the engineering shop, room 120. Bring safety glasses; the club has spares at the door.',
        score: 0.032787,
        fetched_at: at(-3 * HOUR),
      },
      {
        chunk_id: 'c2',
        source_key: 'club/faq',
        title: 'Club FAQ',
        url: 'https://robotics.example.org/faq',
        category: 'club',
        public: false,
        content: 'Do I need experience to join a build night? No. New members pair with a sub-team lead for their first three sessions.',
        score: 0.016129,
        fetched_at: at(-20 * HOUR),
      },
    ],
  };
}

// The full text of club/build-nights, as the source page reads it, with the first search result marked.
function buildSourceText(source: Source) {
  return {
    source: { ...source, content_hash: 'b1d5e0', version_id: 'v1', own: true, text_chars: 2140 },
    passages: [
      ['p0', '# Build nights'],
      ['p1', 'Build nights are open shop hours for every member. Sub-teams use them to build, test and fix the robot between competitions.'],
      ['c1', 'Build nights run every Tuesday and Thursday from 6 to 9 pm in the engineering shop, room 120. Bring safety glasses; the club has spares at the door.'],
      ['p3', '## What to bring\nA laptop with the team repository cloned.\nClosed-toe shoes. The shop does not admit sandals.\nYour shop badge, if you have one.'],
      ['p4', '## First visit\nNew members pair with a sub-team lead for their first three sessions. The lead shows the tools, the parts shelves and the sign-out sheet.'],
      ['p5', '## Power tools\nOnly members with the shop safety sign-off use the drill press, the band saw and the mill. Ask a lead to book the sign-off.'],
      ['p6', 'Parking: lot 59 is free after 5 pm. The shop door locks at 9:15 pm.'],
    ].map(([id, text], ordinal) => ({ id, ordinal, text })),
    focus: ['c1'],
    offset: 0,
    next_offset: null,
    total: 7,
  };
}
