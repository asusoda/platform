// @vitest-environment jsdom
import { cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tokens } from '../../lib/auth';
import type { KnowledgeSource, KnowledgeSourceText } from '../../lib/types';
import { BASE, moduleOff, openApp, requests, serve, stubBrowser } from '../../test/app';

const source = (overrides: Partial<KnowledgeSource>): KnowledgeSource => ({
  id: 's1',
  key: 'docs/hours',
  url: 'https://example.edu/hours',
  title: 'Library hours',
  category: 'pages',
  public: false,
  version_id: 'v1',
  content_hash: 'abc',
  embedding_model: null,
  chunk_count: 3,
  fetched_at: null,
  updated_at: null,
  crawl: { fetch_every_hours: 24, extractor: null, enabled: true, last_attempt_at: null, last_error: null },
  ...overrides,
});

const sources = [
  source({}),
  source({
    id: 's2',
    key: 'docs/dining',
    title: null,
    url: 'https://example.edu/dining',
    crawl: { fetch_every_hours: 24, extractor: null, enabled: true, last_attempt_at: null, last_error: 'The page answered 404' },
  }),
];

const text: KnowledgeSourceText = {
  source: { ...source({}), own: true, text_chars: 40 },
  passages: [{ id: 'p1', ordinal: 0, text: 'The library opens at 7am.' }],
  focus: [],
  offset: 0,
  next_offset: null,
  total: 1,
};

beforeEach(() => {
  tokens.set('test-token');
  stubBrowser();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokens.clear();
});

describe('knowledge page', () => {
  it('lists the sources with their crawl errors', async () => {
    serve({ ...BASE, '/api/dashboard/soda/knowledge/sources': { sources, can_publish: true } });
    openApp('/soda/knowledge');
    expect(await screen.findByText('docs/hours')).toBeTruthy();
    expect(screen.getByText('Library hours')).toBeTruthy();
    expect(screen.getByText('The page answered 404')).toBeTruthy();
  });

  it('finds a source by its key in a long list', async () => {
    const user = userEvent.setup();
    const many = [...sources, ...Array.from({ length: 10 }, (_, index) => source({ id: `m${index}`, key: `docs/page-${index}`, title: null }))];
    serve({ ...BASE, '/api/dashboard/soda/knowledge/sources': { sources: many, can_publish: true } });
    openApp('/soda/knowledge');
    await user.type(await screen.findByPlaceholderText('Find a source by key, title or URL'), 'dining');
    expect(screen.queryByText('docs/hours')).toBeNull();
    expect(screen.getByText('docs/dining')).toBeTruthy();
    expect(screen.getByText('1 of 12 sources')).toBeTruthy();
    await user.type(screen.getByPlaceholderText('Find a source by key, title or URL'), 'nothing');
    expect(await screen.findByText('No source matches')).toBeTruthy();
  });

  it('turns the crawl of a source off', async () => {
    const user = userEvent.setup();
    serve({
      ...BASE,
      '/api/dashboard/soda/knowledge/sources': { sources, can_publish: true },
      'PUT /api/dashboard/soda/knowledge/crawls/docs/hours': {},
    });
    openApp('/soda/knowledge');
    await user.click((await screen.findAllByRole('switch'))[0]);
    await vi.waitFor(() => expect(requests).toContain('PUT /api/dashboard/soda/knowledge/crawls/docs/hours'));
  });

  it('says when there is no source, and when the list does not load', async () => {
    serve({ ...BASE, '/api/dashboard/soda/knowledge/sources': { sources: [], can_publish: true } });
    openApp('/soda/knowledge');
    expect(await screen.findByText('No sources yet')).toBeTruthy();
    cleanup();
    serve(BASE);
    openApp('/soda/knowledge');
    expect(await screen.findByText('not found')).toBeTruthy();
  });

  it('says the module is off', async () => {
    serve({ ...BASE, ...moduleOff('knowledge') });
    openApp('/soda/knowledge');
    expect(await screen.findByText('Knowledge is off')).toBeTruthy();
  });
});

describe('knowledge source page', () => {
  it('shows the full text of a source', async () => {
    serve({ ...BASE, '/api/dashboard/soda/knowledge/sources/docs/hours': text });
    openApp('/soda/knowledge/sources/docs/hours');
    expect(await screen.findByText('The library opens at 7am.')).toBeTruthy();
  });

  it('shows the error when the source does not load', async () => {
    serve(BASE);
    openApp('/soda/knowledge/sources/docs/gone');
    expect(await screen.findByText('not found')).toBeTruthy();
  });
});
