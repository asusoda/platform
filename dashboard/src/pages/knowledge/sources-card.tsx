// The list of sources with its filters: a pill for each domain, a category, and a search field for a long list.
import { Database, ScrollText } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Card, CardHeader, cx, EmptyState, ListBody, SearchInput, Select, ShowMore, useShowMore } from '../../components/ui';
import { count } from '../../lib/format';
import type { KnowledgeSource } from '../../lib/types';
import { type RowActions, SourceTable } from './source-table';
import type { SourceFilter } from './use-sources';

// A shorter list needs no search field.
const SEARCH_FROM = 11;

export function SourcesCard({
  prefix,
  sources,
  filter,
  categories,
  isLoaded,
  isLoading,
  addButtons,
  ...rowActions
}: {
  prefix: string;
  sources: KnowledgeSource[];
  filter: SourceFilter;
  categories: string[];
  isLoaded: boolean;
  isLoading: boolean;
  addButtons: ReactNode;
} & RowActions) {
  const page = useShowMore(filter.shown, filter.key);
  return (
    <Card>
      <CardHeader
        title="Sources"
        hint={isLoaded ? `${count(filter.shown.length)} of ${count(sources.length)} sources` : undefined}
        action={
          <div className="flex items-center gap-2">
            <Link
              to={`/${prefix}/activity?tab=knowledge`}
              className="flex h-8 items-center gap-1.5 rounded-md px-2 text-xs whitespace-nowrap text-muted hover:bg-panel-2 hover:text-fg"
            >
              <ScrollText className="size-3.5" /> Run log
            </Link>
            {categories.length > 1 ? <CategorySelect categories={categories} value={filter.category} onChange={filter.setCategory} /> : null}
          </div>
        }
      />
      {sources.length >= SEARCH_FROM ? (
        <div className="border-b border-line p-3">
          <SearchInput
            value={filter.text}
            onChange={(event) => filter.setText(event.target.value)}
            placeholder="Find a source by key, title or URL"
            aria-label="Find a source"
          />
        </div>
      ) : null}
      <ListBody loading={isLoading} isEmpty={!filter.shown.length} empty={<NoSources hasSources={sources.length > 0} addButtons={addButtons} />}>
        <SourceTable prefix={prefix} sources={page.shown} {...rowActions} />
        <ShowMore list={page} noun="sources" />
      </ListBody>
    </Card>
  );
}

function CategorySelect({ categories, value, onChange }: { categories: string[]; value: string; onChange: (category: string) => void }) {
  return (
    <Select value={value} onChange={(event) => onChange(event.target.value)} aria-label="Filter by category" className="h-8 w-auto text-xs">
      <option value="">All categories</option>
      {categories.map((category) => (
        <option key={category} value={category}>
          {category}
        </option>
      ))}
    </Select>
  );
}

function NoSources({ hasSources, addButtons }: { hasSources: boolean; addButtons: ReactNode }) {
  if (hasSources) {
    return (
      <EmptyState icon={Database} title="No source matches">
        Try another word, domain or category.
      </EmptyState>
    );
  }
  return (
    <EmptyState icon={Database} title="No sources yet" action={<div className="flex gap-2">{addButtons}</div>}>
      Upload documents, add a page to crawl, or subscribe to shared content on Explore.
    </EmptyState>
  );
}

// One pill for all domains and one for each domain, with its source count. An empty value is all domains.
export function DomainFilter({
  total,
  domains,
  value,
  onChange,
}: {
  total: number;
  domains: [string, number][];
  value: string;
  onChange: (domain: string) => void;
}) {
  const pills: [string, number][] = [['', total], ...domains];
  return (
    <div role="tablist" aria-label="Domains" className="mb-3 flex flex-wrap gap-1.5">
      {pills.map(([domain, sourceCount]) => (
        <button
          key={domain || 'all'}
          type="button"
          role="tab"
          aria-selected={value === domain}
          onClick={() => onChange(domain)}
          className={cx(
            'flex h-7 items-center gap-1.5 rounded-full border px-3 text-xs transition-colors',
            value === domain ? 'border-fg bg-fg text-bg' : 'border-line text-muted hover:text-fg',
          )}
        >
          <span className={domain ? 'font-mono' : undefined}>{domain || 'All domains'}</span>
          <span className="tabular-nums opacity-70">{sourceCount}</span>
        </button>
      ))}
    </div>
  );
}
