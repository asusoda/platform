// What every part of the Knowledge pages uses: the paths, and the refetch after a change.
import { keepPreviousData, queryOptions, useQueryClient } from '@tanstack/react-query';
import { api } from '../../lib/api';
import { keyPath } from '../../lib/format';
import type { KnowledgeRun } from '../../lib/types';

export const knowledgePath = (prefix: string) => `/api/dashboard/${prefix}/knowledge`;

// The last crawls and uploads. The Knowledge runs tab and the timeline of Activity share it.
export const knowledgeRunsQuery = (prefix: string, failedOnly = false) =>
  queryOptions({
    queryKey: ['knowledge', prefix, 'runs', failedOnly],
    queryFn: () => api<{ runs: KnowledgeRun[] }>(`${knowledgePath(prefix)}/runs?limit=200${failedOnly ? '&failed=1' : ''}`),
    enabled: Boolean(prefix),
    placeholderData: keepPreviousData,
  });

// Refetches the knowledge queries and the overview after a change.
export function useRefreshKnowledge(prefix: string) {
  const client = useQueryClient();
  return () => {
    client.invalidateQueries({ queryKey: ['knowledge', prefix] });
    client.invalidateQueries({ queryKey: ['overview', prefix] });
  };
}

// The dashboard path of the full text of a source. chunk marks a search result passage in it.
export function sourcePath(prefix: string, key: string, chunk?: string): string {
  const path = `/${prefix}/knowledge/sources/${keyPath(key)}`;
  return chunk ? `${path}?chunk=${encodeURIComponent(chunk)}` : path;
}

// The categories in use, as suggestions for a text field with the same list id.
export function CategorySuggestions({ id, categories }: { id: string; categories: string[] }) {
  return (
    <datalist id={id}>
      {categories.map((category) => (
        <option key={category} value={category} />
      ))}
    </datalist>
  );
}
