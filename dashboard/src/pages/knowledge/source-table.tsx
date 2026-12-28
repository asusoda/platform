// The sources table. The key and title of a row open the full text of the source.
import { Pencil, Play } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Badge, Button, cx, DeleteButton, Dot, Switch, Table, Td, Th, Tr } from '../../components/ui';
import { type Tone, timeAgo } from '../../lib/format';
import type { KnowledgeSource } from '../../lib/types';
import { sourcePath } from './shared';
import type { SourceChanges } from './use-sources';

export type RowActions = {
  changes: SourceChanges;
  onRun: (source: KnowledgeSource) => void;
  onEdit: (source: KnowledgeSource) => void;
};

export function SourceTable({ prefix, sources, ...actions }: { prefix: string; sources: KnowledgeSource[] } & RowActions) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Source</Th>
          <Th className="hidden md:table-cell">Category</Th>
          <Th className="hidden text-right lg:table-cell">Passages</Th>
          <Th className="hidden lg:table-cell">Fetched</Th>
          <Th className="hidden sm:table-cell">Schedule</Th>
          <Th className="hidden sm:table-cell">
            <span className="sr-only">Actions</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {sources.map((source) => (
          <SourceRow key={source.key} prefix={prefix} source={source} {...actions} />
        ))}
      </tbody>
    </Table>
  );
}

// On a small screen the buttons show under the source and not in their own column.
function SourceRow({ prefix, source, ...actions }: { prefix: string; source: KnowledgeSource } & RowActions) {
  const lastAttempt = source.crawl?.last_attempt_at;
  return (
    <Tr>
      <Td className="w-full max-w-0 py-2.5">
        <SourceName prefix={prefix} source={source}>
          <SourceActions source={source} className="mt-2 sm:hidden" {...actions} />
        </SourceName>
      </Td>
      <Td className="hidden md:table-cell">
        <Badge>{source.category}</Badge>
      </Td>
      <Td className="hidden text-right text-xs text-muted tabular-nums lg:table-cell">{source.chunk_count}</Td>
      <Td className="hidden text-xs whitespace-nowrap text-muted tabular-nums lg:table-cell">
        <span title={lastAttempt ? `Last attempt ${timeAgo(lastAttempt)}` : undefined}>{timeAgo(source.fetched_at)}</span>
      </Td>
      <Td className="hidden whitespace-nowrap sm:table-cell">
        {source.crawl?.enabled ? (
          <span className="text-xs text-muted">{scheduleText(source)}</span>
        ) : (
          <Badge>{scheduleText(source)}</Badge>
        )}
      </Td>
      <Td className="hidden pl-0 sm:table-cell">
        <SourceActions source={source} className="justify-end" {...actions} />
      </Td>
    </Tr>
  );
}

function SourceName({ prefix, source, children }: { prefix: string; source: KnowledgeSource; children: ReactNode }) {
  return (
    <div className="flex items-start gap-2.5">
      <span className="mt-1.5">
        <Dot tone={sourceTone(source)} />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 items-center gap-2">
          <Link
            to={sourcePath(prefix, source.key)}
            className="truncate rounded-sm font-mono text-xs font-medium underline-offset-2 hover:underline"
            title={`Read ${source.key}`}
          >
            {source.key}
          </Link>
          {source.public ? <Badge tone="active">public</Badge> : null}
        </div>
        <div className="mt-0.5 truncate text-xs text-muted" title={source.url ?? undefined}>
          {source.title ? <span className="text-fg/80">{source.title}</span> : null}
          {source.title && source.url ? ' · ' : null}
          {source.url}
          {source.title || source.url ? null : 'no URL'}
        </div>
        {source.crawl?.last_error ? (
          <div className="mt-0.5 line-clamp-2 text-xs text-bad" title={source.crawl.last_error}>
            {source.crawl.last_error}
          </div>
        ) : null}
        <div className="mt-0.5 text-xs text-muted sm:hidden">
          {scheduleText(source)} · {source.chunk_count} passages
        </div>
        {children}
      </div>
    </div>
  );
}

// Crawled sources get schedule, run and edit controls; every source can be deleted.
function SourceActions({ source, changes, onRun, onEdit, className }: { source: KnowledgeSource; className: string } & RowActions) {
  const { toggle, remove } = changes;
  const isRemoving = remove.isPending && remove.variables === source.key;
  return (
    <div className={cx('flex items-center gap-1', className)}>
      {source.crawl ? (
        <>
          <Switch
            checked={source.crawl.enabled}
            onChange={() => toggle.mutate(source)}
            disabled={toggle.isPending && toggle.variables?.key === source.key}
            label={`Crawl ${source.key} on schedule`}
          />
          <Button variant="ghost" size="icon" title="Run now" aria-label={`Run crawl of ${source.key} now`} onClick={() => onRun(source)}>
            <Play className="size-4" />
          </Button>
          <Button variant="ghost" size="icon" title="Edit" aria-label={`Edit ${source.key}`} onClick={() => onEdit(source)}>
            <Pencil className="size-4" />
          </Button>
        </>
      ) : null}
      <DeleteButton
        label={`Delete ${source.key}`}
        question={`Delete ${source.key} and its ${source.chunk_count} passages? Agents stop finding it at once.`}
        onDelete={() => remove.mutate(source.key)}
        className={cx(isRemoving && 'opacity-50')}
      />
    </div>
  );
}

function sourceTone(source: KnowledgeSource): Tone {
  if (!source.crawl) return source.chunk_count ? 'ok' : 'muted';
  if (!source.crawl.enabled) return 'muted';
  if (source.crawl.last_error) return 'bad';
  return source.fetched_at ? 'ok' : 'warn';
}

// How the text of the source gets here: a crawl every few hours, a client that writes it, or an uploaded document.
function scheduleText(source: KnowledgeSource): string {
  if (!source.crawl) return source.url ? 'written by client' : 'document';
  if (!source.crawl.enabled) return 'paused';
  const hours = source.crawl.fetch_every_hours;
  return hours % 24 === 0 ? `every ${hours / 24}d` : `every ${hours}h`;
}
