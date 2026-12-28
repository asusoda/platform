// The last runs of a feed and the last items it found.
import { Badge, Dialog, Dot, ErrorNote, SkeletonRows, Table, Td, Th, Tr } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import type { FeedRun, FeedRuns } from '../../lib/types';
import { useFeedHistory } from './use-feeds';

export function FeedHistory({ prefix, feedKey, onClose }: { prefix: string; feedKey: string | null; onClose: () => void }) {
  const history = useFeedHistory(prefix, feedKey);
  return (
    <Dialog
      open={Boolean(feedKey)}
      onClose={onClose}
      title={`History of ${feedKey ?? ''}`}
      description="The last 50 runs and items."
      wide
    >
      {history.error ? <ErrorNote error={history.error} /> : null}
      {history.isLoading ? (
        <SkeletonRows />
      ) : (
        <>
          <h3 className="mb-2 text-sm font-medium">Runs</h3>
          <Runs runs={history.data?.runs ?? []} />
          <h3 className="mb-2 mt-6 text-sm font-medium">Items</h3>
          <Items items={history.data?.items ?? []} />
        </>
      )}
    </Dialog>
  );
}

function Runs({ runs }: { runs: FeedRun[] }) {
  if (!runs.length) return <p className="text-sm text-muted">No runs yet.</p>;
  return (
    <Table>
      <thead>
        <tr>
          <Th>When</Th>
          <Th>Result</Th>
          <Th className="hidden sm:table-cell">Took</Th>
        </tr>
      </thead>
      <tbody>
        {runs.map((run, index) => (
          <Tr key={`${run.started_at}-${index}`}>
            <Td className="whitespace-nowrap">
              <span className="flex items-center gap-2">
                <Dot tone={run.error ? 'bad' : 'ok'} />
                {timeAgo(run.started_at)}
              </span>
            </Td>
            <Td className="text-sm">
              {runSummary(run)}
              {run.error ? <div className="text-xs text-bad">{run.error}</div> : null}
            </Td>
            <Td className="hidden whitespace-nowrap text-muted sm:table-cell">{(run.duration_ms / 1000).toFixed(1)}s</Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

function Items({ items }: { items: FeedRuns['items'] }) {
  if (!items.length) return <p className="text-sm text-muted">No items yet.</p>;
  return (
    <ul className="divide-y divide-line text-sm">
      {items.map((item, index) => (
        <li key={`${item.created_at}-${index}`} className="flex items-center gap-3 py-2">
          <span className="min-w-0 flex-1 truncate">{item.title}</span>
          <Badge>{item.posted ? 'posted' : 'recorded'}</Badge>
          <span className="whitespace-nowrap text-xs text-muted">{timeAgo(item.created_at)}</span>
        </li>
      ))}
    </ul>
  );
}

function runSummary(run: FeedRun): string {
  if (run.found === null) return 'source not read';
  if (run.recorded) return `${run.found} listed, ${run.new} recorded without posting`;
  return `${run.found} listed, ${run.new} new, ${run.posted} posted`;
}
