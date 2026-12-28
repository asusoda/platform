// The sources of the org: the list, its totals, the filter above it, and the changes of one row.
import { useMutation, useQuery } from '@tanstack/react-query';
import { useDeferredValue, useMemo, useState } from 'react';
import { api, send } from '../../lib/api';
import { keyPath } from '../../lib/format';
import type { KnowledgeSource } from '../../lib/types';
import { crawlBody } from './crawl';
import { knowledgePath, useRefreshKnowledge } from './shared';

// the crawl runs in the background and nobody tells the page when its done. so we look every 5 seconds for a while,
// and then stop, because asking forever is just wasted requests.
// How long the sources list refetches every 5 seconds after a crawl or sync starts.
const WATCH_MS = 90_000;
const WATCH_EVERY_MS = 5_000;

const NO_SOURCES: KnowledgeSource[] = [];

export function useSources(prefix: string) {
  const [watchUntil, setWatchUntil] = useState(0);
  const query = useQuery({
    queryKey: ['knowledge', prefix, 'sources'],
    queryFn: () => api<{ sources: KnowledgeSource[]; can_publish: boolean }>(`${knowledgePath(prefix)}/sources`),
    enabled: Boolean(prefix),
    refetchInterval: () => (Date.now() < watchUntil ? WATCH_EVERY_MS : false),
  });
  return {
    sources: query.data?.sources ?? NO_SOURCES,
    canPublish: query.data?.can_publish ?? false,
    isLoaded: query.data !== undefined,
    isLoading: query.isLoading,
    error: query.error,
    watch: () => setWatchUntil(Date.now() + WATCH_MS),
  };
}

export function useSourceChanges(prefix: string) {
  const refresh = useRefreshKnowledge(prefix);
  const toggle = useMutation({
    mutationFn: (source: KnowledgeSource) =>
      send(`${knowledgePath(prefix)}/crawls/${keyPath(source.key)}`, 'PUT', crawlBody(source, { enabled: !source.crawl?.enabled })),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (key: string) => send(`${knowledgePath(prefix)}/sources/${keyPath(key)}`, 'DELETE'),
    onSuccess: refresh,
  });
  return { toggle, remove, error: toggle.error ?? remove.error };
}

export type SourceChanges = ReturnType<typeof useSourceChanges>;

export type SourceTotals = {
  crawled: number;
  failing: number;
  passages: number;
  categories: string[];
  domains: [string, number][];
};

export function useSourceTotals(sources: KnowledgeSource[]): SourceTotals {
  return useMemo(() => {
    const crawled = sources.filter((source) => source.crawl);
    return {
      crawled: crawled.length,
      failing: crawled.filter((source) => source.crawl?.last_error).length,
      passages: sources.reduce((sum, source) => sum + source.chunk_count, 0),
      categories: [...new Set(sources.map((source) => source.category))].sort(),
      domains: countBy(sources.map((source) => domainOf(source.key))),
    };
  }, [sources]);
}

export function useSourceFilter(sources: KnowledgeSource[]) {
  const [text, setText] = useState('');
  const [category, setCategory] = useState('');
  const [domain, setDomain] = useState('');
  const search = useDeferredValue(text.trim().toLowerCase());
  const shown = useMemo(() => {
    const isShown = (source: KnowledgeSource) =>
      (!category || source.category === category) && (!domain || domainOf(source.key) === domain) && (!search || matches(source, search));
    return sources.filter(isShown);
  }, [sources, category, domain, search]);
  return { text, setText, category, setCategory, domain, setDomain, shown, key: `${category}|${domain}|${search}` };
}

export type SourceFilter = ReturnType<typeof useSourceFilter>;

function matches(source: KnowledgeSource, search: string): boolean {
  const texts = [source.key, source.title, source.url];
  return texts.some((text) => text?.toLowerCase().includes(search));
}

// The domain of a source is the first part of its key, before the first slash: asu/library-hours is in asu.
export function domainOf(key: string): string {
  const slash = key.indexOf('/');
  return slash > 0 ? key.slice(0, slash) : 'other';
}

function countBy(values: string[]): [string, number][] {
  const counts = new Map<string, number>();
  for (const value of values) counts.set(value, (counts.get(value) ?? 0) + 1);
  return [...counts.entries()].sort(([first], [second]) => first.localeCompare(second));
}
