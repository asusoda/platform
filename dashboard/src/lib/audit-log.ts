// Reads an audit log one page of entries at a time: the log of one org, or the log of every org for the superadmin.
import { useInfiniteQuery } from '@tanstack/react-query';
import { api } from './api';
import type { AuditEntry } from './types';

const PAGE_ROWS = 50;

export type AuditBody = { entries: AuditEntry[] };

type AuditSource = {
  queryKey: readonly unknown[];
  path: string;
  // More of the query string, such as the org to show.
  params?: Record<string, string>;
  isReady?: boolean;
};

// why not page 1, 2, 3? new entries come in on top while you read, so page 2 would show some rows again. "before this
// id" always continues where you stopped.
export function useAuditLog({ queryKey, path, params = {}, isReady = true }: AuditSource) {
  return useInfiniteQuery({
    queryKey,
    enabled: isReady,
    initialPageParam: 0,
    queryFn: ({ pageParam: beforeId }) => {
      const search = new URLSearchParams({ limit: String(PAGE_ROWS), ...params });
      if (beforeId) search.set('before_id', String(beforeId));
      return api<AuditBody>(`${path}?${search}`);
    },
    // A page that is not full is the last one.
    getNextPageParam: ({ entries }) => (entries.length === PAGE_ROWS ? entries[entries.length - 1].id : undefined),
  });
}
