// Empty, loading and error states, notices, and the footer of long lists.
import { ArrowRight, RotateCw, X } from 'lucide-react';
import { type ComponentType, type ReactNode, useState } from 'react';
import { Link } from 'react-router';
import { count } from '../../lib/format';
import { Button } from './controls';
import { cx } from './cx';
import { Card, DocsLink, StatGrid } from './layout';

// A list or page with nothing in it: an icon, a title, one short line, an action and a link to the docs.
export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
  docs,
}: {
  icon?: ComponentType<{ className?: string }>;
  title?: string;
  children?: ReactNode;
  action?: ReactNode;
  docs?: string;
}) {
  return (
    <div className="flex flex-col items-center px-6 py-10 text-center">
      {Icon ? (
        <span className="mb-3 flex size-9 items-center justify-center rounded-lg border border-line bg-panel-2 text-muted">
          <Icon className="size-4" />
        </span>
      ) : null}
      {title ? <p className="text-sm font-medium">{title}</p> : null}
      {children ? <div className={cx('max-w-sm text-sm text-pretty text-muted', title && 'mt-1')}>{children}</div> : null}
      {action || docs ? (
        <div className="mt-4 flex items-center gap-2">
          {action}
          {docs ? <DocsLink page={docs} /> : null}
        </div>
      ) : null}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx('animate-pulse rounded-md bg-panel-2', className)} />;
}

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div aria-hidden>
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="flex h-12 items-center gap-3 border-b border-line px-4 last:border-0">
          <Skeleton className="size-2 rounded-full" />
          <Skeleton className="h-3 flex-1" />
          <Skeleton className="h-3 w-16" />
        </div>
      ))}
    </div>
  );
}

// A page placeholder in the shape of a header, a row of stats and a list.
export function PageSkeleton({ stats = false }: { stats?: boolean }) {
  return (
    <div role="status" aria-label="Loading">
      <div className="mb-8 space-y-2.5">
        <Skeleton className="h-7 w-48" />
        <Skeleton className="h-4 w-80 max-w-full" />
      </div>
      {stats ? (
        <StatGrid className="mb-6">
          {[0, 1, 2, 3].map((index) => (
            <Card key={index} className="space-y-3 p-4">
              <Skeleton className="h-3 w-20" />
              <Skeleton className="h-7 w-14" />
            </Card>
          ))}
        </StatGrid>
      ) : null}
      <Card>
        <SkeletonRows rows={5} />
      </Card>
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <div className={cx('size-4 animate-spin rounded-full border-2 border-line border-t-fg', className)} />;
}

// The icon of a button, and a spinner in its place while the request runs. With no icon only the spinner shows.
export function BusyIcon({
  isBusy,
  icon: Icon,
  className = 'size-4',
}: {
  isBusy: boolean;
  icon?: ComponentType<{ className?: string }>;
  className?: string;
}) {
  if (isBusy) return <Spinner className="size-3.5" />;
  return Icon ? <Icon className={className} /> : null;
}

export function ErrorNote({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className="animate-in rounded-md border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-pretty text-bad">
      {message}
    </div>
  );
}

// The error of a request or a button, above the content of the page. Nothing shows when there is no error.
export function ErrorAbove({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="mb-4">
      <ErrorNote error={error} />
    </div>
  );
}

// An error inside a card, with the space that a card gives its text.
export function CardError({ error }: { error: unknown }) {
  return (
    <div className="p-4">
      <ErrorNote error={error} />
    </div>
  );
}

// The inside of a card that shows a list: the error, grey rows while the list loads, the empty note, or the list.
export function ListBody({
  error,
  loading,
  rows,
  isEmpty = false,
  empty,
  children,
}: {
  error?: unknown;
  loading?: boolean;
  rows?: number;
  isEmpty?: boolean;
  empty?: ReactNode;
  children: ReactNode;
}) {
  if (error) return <CardError error={error} />;
  if (loading) return <SkeletonRows rows={rows} />;
  if (isEmpty) return empty;
  return children;
}

// The main request of a page failed: the error and a button that tries again.
export function PageError({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div className="flex flex-wrap items-start gap-3">
      <div className="min-w-0 flex-1">
        <ErrorNote error={error} />
      </div>
      {retry ? (
        <Button onClick={retry}>
          <RotateCw className="size-4" /> Try again
        </Button>
      ) : null}
    </div>
  );
}

// A line above the page content that links to the page that fixes something, such as a missing integration.
export function BannerLink({
  to,
  icon: Icon,
  tone = 'warn',
  label,
  children,
}: {
  to: string;
  icon: ComponentType<{ className?: string }>;
  tone?: 'warn' | 'bad';
  label: string;
  children: ReactNode;
}) {
  return (
    <Link
      to={to}
      className="mb-6 flex animate-in items-center gap-3 rounded-lg border border-line bg-panel px-4 py-2.5 text-sm shadow-xs transition-colors hover:bg-panel-2/60"
    >
      <Icon className={cx('size-4 shrink-0', tone === 'bad' ? 'text-bad' : 'text-warn')} />
      <span className="min-w-0 flex-1">{children}</span>
      <span className="flex shrink-0 items-center gap-1 text-xs text-muted">
        {label} <ArrowRight className="size-3.5" />
      </span>
    </Link>
  );
}

// A message that an action worked.
export function OkNote({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <p role="status" className={cx('animate-in rounded-md border border-ok/30 bg-ok/10 px-3 py-2 text-sm text-ok', className)}>
      {children}
    </p>
  );
}

// A status message the officer can close, shown above the page content.
export function Notice({ children, onDismiss }: { children: ReactNode; onDismiss: () => void }) {
  return (
    <div
      role="status"
      className="mb-4 flex animate-in items-start gap-3 rounded-lg border border-line bg-panel py-2.5 pr-2.5 pl-3.5 text-sm shadow-xs"
    >
      <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-info" aria-hidden />
      <div className="min-w-0 flex-1 text-pretty">{children}</div>
      <Button variant="ghost" size="icon" aria-label="Dismiss" className="-my-1 size-7" onClick={onDismiss}>
        <X className="size-3.5" />
      </Button>
    </div>
  );
}

// The first items of a list, step more on each call of more(). The count goes back to step when resetKey changes,
// such as when the filter changes. A refetch of the same list keeps the count.
export function useShowMore<T>(items: T[], resetKey: unknown, step = 100) {
  const [limit, setLimit] = useState(step);
  const [key, setKey] = useState(resetKey);
  if (key !== resetKey) {
    setKey(resetKey);
    setLimit(step);
  }
  return {
    shown: items.length > limit ? items.slice(0, limit) : items,
    total: items.length,
    step,
    more: () => setLimit((current) => current + step),
  };
}

// The footer of a long list: how many rows show, and a button that shows the next rows.
export function ShowMore({ list, noun }: { list: { shown: unknown[]; total: number; step: number; more: () => void }; noun: string }) {
  if (list.shown.length >= list.total) return null;
  const next = Math.min(list.step, list.total - list.shown.length);
  return (
    <div className="flex items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-xs text-muted">
      <span className="tabular-nums">
        {count(list.shown.length)} of {count(list.total)} {noun}
      </span>
      <Button variant="ghost" size="sm" onClick={list.more}>
        Show {count(next)} more
      </Button>
    </div>
  );
}

type PagedList = { hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown };

// The button under a list that the server sends page by page. It goes away after the last page.
export function LoadMore({ list, className }: { list: PagedList; className?: string }) {
  if (!list.hasNextPage) return null;
  return (
    <div className={cx('flex justify-center', className)}>
      <Button onClick={() => list.fetchNextPage()} disabled={list.isFetchingNextPage}>
        Load more
      </Button>
    </div>
  );
}
