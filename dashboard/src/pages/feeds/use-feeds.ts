// The feed requests: the feeds of an org, the feeds that its submodules offer, the runs of one feed, and the changes.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, send } from '../../lib/api';
import type { Feed, FeedPreset, FeedRuns } from '../../lib/types';

const HISTORY_REFETCH_MS = 10_000;

export type FeedKind = Feed['kind'];
// What the API takes to create a feed.
export type FeedRequest = { kind: FeedKind; destination_id: number; every_hours: number; config: Record<string, unknown> };

const feedsPath = (prefix: string) => `/api/feeds/${prefix}`;
const feedPath = (prefix: string, key: string) => `${feedsPath(prefix)}/feeds/${key}`;

export function useFeeds(prefix: string) {
  return useQuery({
    queryKey: ['feeds', prefix],
    queryFn: () => api<{ feeds: Feed[] }>(`${feedsPath(prefix)}/feeds`),
    select: (body) => body.feeds,
  });
}

export function useFeedPresets(prefix: string) {
  return useQuery({
    queryKey: ['feeds', prefix, 'presets'],
    queryFn: () => api<{ presets: FeedPreset[] }>(`${feedsPath(prefix)}/presets`),
    select: (body) => body.presets,
  });
}

// The last runs and items of one feed. key is null while no feed is open.
export function useFeedHistory(prefix: string, key: string | null) {
  return useQuery({
    queryKey: ['feeds', prefix, 'history', key],
    queryFn: () => api<FeedRuns>(`${feedPath(prefix, key ?? '')}/history`),
    enabled: Boolean(key),
    refetchInterval: HISTORY_REFETCH_MS,
  });
}

export function useCreateFeed(prefix: string, onDone: () => void) {
  const refresh = useRefreshFeeds(prefix);
  return useMutation({
    mutationFn: ({ key, request }: { key: string; request: FeedRequest }) => send(feedPath(prefix, key), 'PUT', request),
    onSuccess: () => {
      refresh();
      onDone();
    },
  });
}

// The buttons of a feed row, and the error of the one pressed last.
export function useFeedActions(prefix: string) {
  const refresh = useRefreshFeeds(prefix);
  const toggle = useMutation({
    mutationFn: (feed: Feed) => send(feedPath(prefix, feed.key), 'PUT', { enabled: !feed.enabled }),
    onSuccess: refresh,
  });
  const run = useMutation({
    mutationFn: (feed: Feed) => send(`${feedPath(prefix, feed.key)}/run`, 'POST', {}),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (feed: Feed) => send(feedPath(prefix, feed.key), 'DELETE'),
    onSuccess: refresh,
  });
  // three buttons, three errors, one place to show them. so show the newest one, not an old one from a button you
  // pressed before.
  const [latest] = [toggle, run, remove].sort((first, second) => second.submittedAt - first.submittedAt);
  return { toggle, run, remove, error: latest.error };
}

function useRefreshFeeds(prefix: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ['feeds', prefix] });
}
