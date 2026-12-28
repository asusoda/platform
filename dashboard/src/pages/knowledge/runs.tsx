// The latest crawls and uploads of the org, newest first.
import { useQuery } from '@tanstack/react-query';
import { ScrollText } from 'lucide-react';
import { useState } from 'react';
import {
  Badge,
  Card,
  CardHeader,
  Dot,
  EmptyState,
  ErrorAbove,
  ListBody,
  Select,
  ShowMore,
  Table,
  Td,
  Th,
  Tr,
  useShowMore,
} from '../../components/ui';
import { timeAgo, type Tone } from '../../lib/format';
import { useCurrentOrg } from '../../lib/org';
import type { KnowledgeRun } from '../../lib/types';
import { knowledgeRunsQuery } from './shared';

const ROWS_AT_ONCE = 50;
const RUNS_REFETCH_MS = 15_000;

export function KnowledgeRuns() {
  const { prefix } = useCurrentOrg();
  const [failedOnly, setFailedOnly] = useState(false);
  const runs = useQuery({ ...knowledgeRunsQuery(prefix, failedOnly), refetchInterval: RUNS_REFETCH_MS });
  const list = runs.data?.runs ?? [];
  const page = useShowMore(list, failedOnly, ROWS_AT_ONCE);
  return (
    <>
      <ErrorAbove error={runs.error} />
      <Card>
        <CardHeader
          title="Knowledge runs"
          hint="The last 500 crawls and uploads."
          action={
            <Select
              value={failedOnly ? 'failed' : 'all'}
              onChange={(event) => setFailedOnly(event.target.value === 'failed')}
              aria-label="Show"
              className="h-8 w-auto text-xs"
            >
              <option value="all">All runs</option>
              <option value="failed">Failed only</option>
            </Select>
          }
        />
        <ListBody
          loading={runs.isLoading}
          rows={8}
          isEmpty={!list.length}
          empty={
            <EmptyState icon={ScrollText} title={failedOnly ? 'No failed runs' : 'No runs yet'}>
              Crawls and uploads show here when they run.
            </EmptyState>
          }
        >
          <Table>
            <thead>
              <tr>
                <Th>Source</Th>
                <Th className="hidden sm:table-cell">Kind</Th>
                <Th>Result</Th>
                <Th className="hidden text-right md:table-cell">Took</Th>
                <Th className="text-right">When</Th>
              </tr>
            </thead>
            <tbody>
              {page.shown.map((run) => (
                <RunRow key={run.id} run={run} />
              ))}
            </tbody>
          </Table>
          <ShowMore list={page} noun="runs" />
        </ListBody>
      </Card>
    </>
  );
}

function RunRow({ run }: { run: KnowledgeRun }) {
  return (
    <Tr>
      <Td className="max-w-0 py-2.5 sm:w-1/3">
        <span className="flex items-center gap-2">
          <Dot tone={runTone(run)} />
          <span className="truncate font-mono text-xs" title={run.source_key}>
            {run.source_key}
          </span>
        </span>
      </Td>
      <Td className="hidden sm:table-cell">
        <Badge>{run.kind}</Badge>
      </Td>
      <Td className="text-sm">
        {resultText(run)}
        {run.error ? (
          <div className="line-clamp-2 text-xs text-bad" title={run.error}>
            {run.error}
          </div>
        ) : null}
      </Td>
      <Td className="hidden text-right text-xs whitespace-nowrap text-muted tabular-nums md:table-cell">
        {(run.duration_ms / 1000).toFixed(1)}s
      </Td>
      <Td className="text-right text-xs whitespace-nowrap text-muted tabular-nums">{timeAgo(run.started_at)}</Td>
    </Tr>
  );
}

function runTone(run: KnowledgeRun): Tone {
  if (run.error) return 'bad';
  return run.changed ? 'ok' : 'muted';
}

function resultText(run: KnowledgeRun): string {
  if (run.error) return 'failed';
  if (!run.changed) return `unchanged, ${run.chunks ?? 0} passages`;
  return `indexed ${run.chunks ?? 0} passages`;
}
