// A search box that runs the same search as the agents, to see what they would find.
import { useMutation } from '@tanstack/react-query';
import { ExternalLink, FileText, Search } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Link } from 'react-router';
import { Badge, BusyIcon, Button, Card, CardError, CardHeader, Code, EmptyState, Input, Mono, Select } from '../../components/ui';
import { send } from '../../lib/api';
import type { SearchResponse, SearchResult } from '../../lib/types';
import { knowledgePath, sourcePath } from './shared';

const RESULTS = 8;

export function TestSearch({ prefix, categories }: { prefix: string; categories: string[] }) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const search = useMutation({
    mutationFn: () =>
      send<SearchResponse>(`${knowledgePath(prefix)}/search`, 'POST', {
        query: query.trim(),
        category: category || undefined,
        top_k: RESULTS,
      }),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (query.trim()) search.mutate();
  };
  return (
    <Card className="mt-6">
      <CardHeader title="Test search" />
      <form className="grid gap-2 border-b border-line p-4 sm:grid-cols-[minmax(0,1fr)_11rem_auto]" onSubmit={submit}>
        <Input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="When is the next build night?"
          aria-label="Search query"
        />
        <Select value={category} onChange={(event) => setCategory(event.target.value)} aria-label="Category">
          <option value="">All categories</option>
          {categories.map((category) => (
            <option key={category} value={category}>
              {category}
            </option>
          ))}
        </Select>
        <Button variant="primary" disabled={!query.trim() || search.isPending} className="h-9">
          <BusyIcon isBusy={search.isPending} icon={Search} />
          Search
        </Button>
      </form>
      {search.error ? <CardError error={search.error} /> : null}
      {search.data && !search.error ? <SearchResults prefix={prefix} response={search.data} /> : null}
    </Card>
  );
}

function SearchResults({ prefix, response }: { prefix: string; response: SearchResponse }) {
  if (!response.results.length) {
    return (
      <EmptyState icon={Search} title="No passages match">
        Try other words, or all categories.
      </EmptyState>
    );
  }
  return (
    <>
      {response.dense ? null : (
        <p className="border-b border-line bg-panel-2/40 px-4 py-2 text-xs text-muted">
          Text match only: no embedding service answered, so results did not use vectors.
        </p>
      )}
      <ol>
        {response.results.map((result, index) => (
          <ResultRow key={result.chunk_id} prefix={prefix} result={result} rank={index + 1} />
        ))}
      </ol>
    </>
  );
}

function ResultRow({ prefix, result, rank }: { prefix: string; result: SearchResult; rank: number }) {
  const path = sourcePath(prefix, result.source_key, result.chunk_id);
  return (
    <li className="border-b border-line px-4 py-3 last:border-0">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="w-5 text-xs text-muted tabular-nums">{rank}.</span>
        <Link to={path} className="flex min-w-0 items-center gap-2" title={`Read ${result.source_key}`}>
          <Code className="hover:border-line-strong">{result.source_key}</Code>
          {result.title ? <span className="min-w-0 truncate text-sm font-medium hover:underline">{result.title}</span> : null}
        </Link>
        <Badge>{result.category}</Badge>
        {result.public ? <Badge tone="active">public</Badge> : null}
        <Mono className="ml-auto tabular-nums" title="Reciprocal rank fusion score">
          {result.score.toFixed(4)}
        </Mono>
      </div>
      <p className="mt-1.5 line-clamp-4 pl-7 text-sm whitespace-pre-line text-pretty text-muted">{result.content}</p>
      <div className="mt-1 flex min-w-0 items-center gap-3 pl-7 text-xs text-muted">
        <Link to={path} className="inline-flex shrink-0 items-center gap-1 hover:text-fg">
          <FileText className="size-3" /> Full text
        </Link>
        {result.url ? (
          <a href={result.url} target="_blank" rel="noreferrer" className="inline-flex min-w-0 items-center gap-1 hover:text-fg">
            <span className="truncate">{result.url}</span>
            <ExternalLink className="size-3 shrink-0" />
          </a>
        ) : null}
      </div>
    </li>
  );
}
