// The full text of one knowledge source at /<org>/knowledge/sources/<key>. ?chunk= marks a search result passage.
import { useInfiniteQuery } from '@tanstack/react-query';
import { Check, Copy, ExternalLink, FileText } from 'lucide-react';
import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router';
import {
  BackLink,
  Badge,
  BusyIcon,
  Button,
  buttonClass,
  Card,
  CardHeader,
  cx,
  EmptyState,
  ErrorNote,
  ListBody,
  Mono,
  PageHeader,
  Switch,
  TextButton,
} from '../../components/ui';
import { api } from '../../lib/api';
import { compact, count, keyPath, timeAgo, when } from '../../lib/format';
import { useCurrentOrg } from '../../lib/org';
import type { KnowledgePassage, KnowledgeSourceText } from '../../lib/types';
import { knowledgePath } from './shared';

// How long the copy button says that it copied.
const COPIED_MS = 1500;

export function KnowledgeSourcePage() {
  const { prefix } = useCurrentOrg();
  const key = useParams()['*'] ?? '';
  const [params] = useSearchParams();
  const [fromStart, setFromStart] = useState(false);
  const [showRows, setShowRows] = useState(false);
  const text = useSourceText(prefix, key, params.get('chunk') ?? '', fromStart);
  const { first, passages } = text;
  const offset = first?.offset ?? 0;

  if (text.query.error) {
    return (
      <>
        <BackLink to={`/${prefix}/knowledge`}>Knowledge</BackLink>
        <PageHeader title={key} />
        <ErrorNote error={text.query.error} />
      </>
    );
  }
  return (
    <>
      <BackLink to={`/${prefix}/knowledge`}>Knowledge</BackLink>
      <SourceHeader sourceKey={key} source={first?.source} />
      <SourceFacts source={first?.source} />
      <Card>
        <CardHeader
          title="Text"
          hint={
            first?.total
              ? `Rows ${count(offset + 1)} to ${count(offset + passages.length)} of ${count(first.total)}. Repeated overlap is removed.`
              : undefined
          }
          action={
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-2 text-xs text-muted">
                <Switch checked={showRows} onChange={setShowRows} label="Show passage rows" />
                <span className="hidden sm:inline">Rows</span>
              </label>
              <CopyButton passages={passages} />
            </div>
          }
        />
        <ListBody
          loading={text.query.isLoading}
          rows={8}
          isEmpty={!passages.length}
          empty={
            <EmptyState icon={FileText} title="No text yet">
              No indexed text yet.
            </EmptyState>
          }
        >
          {offset > 0 ? (
            <div className="border-b border-line bg-panel-2/40 px-4 py-2 text-xs text-muted">
              The text starts at the search match.{' '}
              <TextButton tone="strong" onClick={() => setFromStart(true)}>
                Show from the start
              </TextButton>
            </div>
          ) : null}
          <SourceText passages={passages} matches={first?.focus ?? []} showRows={showRows} />
          {text.query.hasNextPage ? (
            <div className="flex justify-center border-t border-line p-3">
              <Button onClick={() => text.query.fetchNextPage()} disabled={text.query.isFetchingNextPage}>
                <BusyIcon isBusy={text.query.isFetchingNextPage} /> Show more text
              </Button>
            </div>
          ) : null}
        </ListBody>
      </Card>
    </>
  );
}

// The text comes in pages. With a chunk, the first page starts near that passage; fromStart starts at the top.
function useSourceText(prefix: string, key: string, chunk: string, fromStart: boolean) {
  const query = useInfiniteQuery({
    queryKey: ['knowledge', prefix, 'source', key, chunk, fromStart],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams();
      if (chunk) params.set('chunk', chunk);
      if (pageParam !== null) params.set('offset', String(pageParam));
      const suffix = params.size ? `?${params}` : '';
      return api<KnowledgeSourceText>(`${knowledgePath(prefix)}/sources/${keyPath(key)}${suffix}`);
    },
    initialPageParam: fromStart ? 0 : (null as number | null),
    getNextPageParam: (last) => last.next_offset,
    enabled: Boolean(prefix && key),
  });
  const pages = query.data?.pages ?? [];
  return { query, first: pages[0] as KnowledgeSourceText | undefined, passages: pages.flatMap((page) => page.passages) };
}

type Source = KnowledgeSourceText['source'];

function SourceHeader({ sourceKey, source }: { sourceKey: string; source?: Source }) {
  return (
    <PageHeader
      title={source ? (source.title ?? source.key) : sourceKey}
      description={
        <span className="flex flex-wrap items-center gap-2">
          <Mono className="text-fg/80">{sourceKey}</Mono>
          {source ? <Badge>{source.category}</Badge> : null}
          {source?.public ? <Badge tone="active">public</Badge> : null}
          {source && !source.own ? <span className="text-xs">From another org</span> : null}
        </span>
      }
      action={
        source?.url ? (
          <a href={source.url} target="_blank" rel="noreferrer" className={buttonClass()}>
            Open page <ExternalLink className="size-3.5" />
          </a>
        ) : null
      }
    />
  );
}

function SourceFacts({ source }: { source?: Source }) {
  return (
    <Card className="mb-6">
      <dl className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-6">
        <Fact label="URL">
          <SourceUrl source={source} />
        </Fact>
        <Fact label="Fetched">
          <span title={source?.fetched_at ? when(source.fetched_at) : undefined}>{source ? timeAgo(source.fetched_at) : '-'}</span>
        </Fact>
        <Fact label="Updated">
          <span title={source?.updated_at ? when(source.updated_at) : undefined}>{source ? timeAgo(source.updated_at) : '-'}</span>
        </Fact>
        <Fact label="Passages">{source ? count(source.chunk_count) : '-'}</Fact>
        <Fact label="Characters">{source?.text_chars ? compact(source.text_chars) : '-'}</Fact>
        <Fact label="Embedding model">
          <span className="font-mono text-xs">{source?.embedding_model ?? 'none'}</span>
        </Fact>
      </dl>
    </Card>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 truncate text-sm">{children}</dd>
    </div>
  );
}

function SourceUrl({ source }: { source?: Source }) {
  if (!source) return '-';
  if (!source.url) return <span className="text-muted">none</span>;
  return (
    <a href={source.url} target="_blank" rel="noreferrer" className="text-muted hover:text-fg" title={source.url}>
      {source.url.replace(/^https?:\/\//, '')}
    </a>
  );
}

function CopyButton({ passages }: { passages: KnowledgePassage[] }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(passages.map((passage) => passage.text).join('\n'));
    setCopied(true);
    setTimeout(() => setCopied(false), COPIED_MS);
  };
  return (
    <Button variant="ghost" onClick={copy} disabled={!passages.length} aria-label="Copy text">
      {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
      <span className="hidden sm:inline">{copied ? 'Copied' : 'Copy'}</span>
    </Button>
  );
}

// The passages one after the other. matches are the ids of the passages that a search found; the page scrolls to the first.
function SourceText({ passages, matches, showRows }: { passages: KnowledgePassage[]; matches: string[]; showRows: boolean }) {
  const firstMatch = passages.find((passage) => matches.includes(passage.id))?.id;
  const firstMatchRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (firstMatch) firstMatchRef.current?.scrollIntoView({ block: 'nearest' });
  }, [firstMatch]);
  return (
    <article className="mx-auto max-w-3xl px-4 py-6 text-[15px] leading-7 text-fg/90 sm:px-8">
      {passages.map((passage) => (
        <Passage
          key={passage.id}
          passage={passage}
          isMatch={matches.includes(passage.id)}
          showRow={showRows}
          matchRef={passage.id === firstMatch ? firstMatchRef : undefined}
        />
      ))}
    </article>
  );
}

function Passage({
  passage,
  isMatch,
  showRow,
  matchRef,
}: {
  passage: KnowledgePassage;
  isMatch: boolean;
  showRow: boolean;
  matchRef?: RefObject<HTMLDivElement | null>;
}) {
  return (
    <>
      {showRow ? (
        <div className="mt-4 mb-2 flex items-center gap-2 text-[11px] text-muted first:mt-0">
          <span className="font-mono">#{passage.ordinal}</span>
          <span className="h-px flex-1 bg-line" />
        </div>
      ) : null}
      <div
        ref={matchRef}
        data-focus={isMatch || undefined}
        className={cx(isMatch ? '-mx-3 my-3 rounded-md border-l-2 border-warn bg-warn/10 px-3 py-2' : 'mb-3', showRow && !isMatch && 'mb-0')}
      >
        {isMatch ? <div className="mb-1 text-[11px] font-medium tracking-wide text-warn uppercase">Search match</div> : null}
        <Paragraphs text={passage.text} />
      </div>
    </>
  );
}

// The lines of a passage as paragraphs. A line that starts with # is a heading.
function Paragraphs({ text }: { text: string }) {
  const lines = text.split('\n').filter((line) => line.trim());
  return lines.map((line, index) => {
    const heading = /^(#{1,6})\s+(.*)$/.exec(line);
    if (heading) {
      return (
        <p key={index} className="mt-5 mb-2 font-semibold text-fg first:mt-0">
          {heading[2]}
        </p>
      );
    }
    return (
      <p key={index} className="mb-3 last:mb-0">
        {line}
      </p>
    );
  });
}
