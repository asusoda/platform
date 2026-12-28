// Error groups, one row for each. A row opens to its facts and stack trace.
import { Check, ChevronRight, RotateCcw } from 'lucide-react';
import { useState } from 'react';
import { compact, timeAgo } from '../lib/format';
import type { ErrorContext, ErrorGroup } from '../lib/types';
import { ErrorStack } from './error-stack';
import type { Selection } from './selection';
import { Badge, Button, Checkbox, cx, Dot } from './ui';

const SOURCE_LABEL: Record<ErrorGroup['source'], string> = {
  api: 'API',
  bot: 'Bot',
  worker: 'Job worker',
  mcp: 'MCP',
  browser: 'Dashboard',
};

// The context keys in the order the details show them.
const CONTEXT_FACTS: [keyof ErrorContext, string][] = [
  ['request', 'Request'],
  ['job', 'Job'],
  ['logger', 'Logger'],
  ['line', 'Logged at'],
  ['release', 'Release'],
  ['host', 'Host'],
  ['pid', 'Process'],
  ['thread', 'Thread'],
  ['python', 'Python'],
];

type ErrorListProps = {
  errors: ErrorGroup[];
  showOrg?: boolean;
  onChange: (action: 'resolve' | 'reopen', ids: number[]) => void;
  isBusy: boolean;
  // With a selection, each row has a checkbox.
  selection?: Selection<number>;
};

export function ErrorList({ errors, showOrg = false, onChange, isBusy, selection }: ErrorListProps) {
  return (
    <ul>
      {errors.map((error) => (
        <ErrorRow
          key={error.id}
          error={error}
          showOrg={showOrg}
          onChange={(action) => onChange(action, [error.id])}
          isBusy={isBusy}
          selection={selection}
        />
      ))}
    </ul>
  );
}

type ErrorRowProps = Omit<ErrorListProps, 'errors' | 'onChange'> & { error: ErrorGroup; onChange: (action: 'resolve' | 'reopen') => void };

// One error group: type, message, where and when, with its details and stack trace on click.
function ErrorRow({ error, showOrg, onChange, isBusy, selection }: ErrorRowProps) {
  const [isOpen, setIsOpen] = useState(false);
  const isResolved = Boolean(error.resolved_at);
  const isSelected = selection?.has(error.id) ?? false;
  const action = isResolved ? 'Reopen' : 'Resolve';
  return (
    <li className={cx('group border-b border-line last:border-0', isSelected && 'bg-panel-2/60')}>
      <div className="flex min-h-14 items-center gap-3 px-4 py-2.5">
        {selection ? (
          <Checkbox checked={isSelected} onChange={() => selection.toggle(error.id)} label={`Select ${error.kind}`} reveal />
        ) : null}
        <button
          type="button"
          onClick={() => setIsOpen((current) => !current)}
          aria-expanded={isOpen}
          className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 text-left"
        >
          <ChevronRight className={cx('size-4 shrink-0 text-muted transition-transform', isOpen && 'rotate-90')} />
          <Dot tone={isResolved ? 'muted' : 'bad'} />
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm">
              <span className="font-medium">{error.kind}</span>
              <span className="text-muted">: {error.message}</span>
            </div>
            <div className="mt-0.5 truncate text-xs text-muted">
              <ErrorPlace error={error} showOrg={showOrg} />
            </div>
          </div>
        </button>
        <Badge tone={isResolved ? 'muted' : 'bad'}>{compact(error.count)}×</Badge>
        <span className="hidden w-20 text-right text-xs text-muted tabular-nums sm:block" title={error.last_seen}>
          {timeAgo(error.last_seen)}
        </span>
        <Button
          variant="ghost"
          size="icon"
          disabled={isBusy}
          onClick={() => onChange(isResolved ? 'reopen' : 'resolve')}
          title={action}
          aria-label={action}
        >
          {isResolved ? <RotateCcw className="size-4" /> : <Check className="size-4" />}
        </Button>
      </div>
      {isOpen ? (
        <div className="space-y-3 border-t border-line bg-panel-2/40 px-4 py-3 text-xs">
          <Details error={error} />
          <ErrorStack text={error.stack || `${error.kind}: ${error.message}`} />
        </div>
      ) : null}
    </li>
  );
}

// The line under the message: the program, the org, the request or job, and the function that raised it.
function ErrorPlace({ error, showOrg }: { error: ErrorGroup; showOrg?: boolean }) {
  const request = error.context?.request ?? error.route;
  return (
    <>
      {SOURCE_LABEL[error.source]}
      {showOrg ? ` · ${error.org ?? 'server'}` : null}
      {request ? ` · ${request}` : null}
      {error.context?.job ? ` · job ${error.context.job}` : null}
      {error.location && error.location !== error.route ? <span className="font-mono"> · {error.location}</span> : null}
    </>
  );
}

// The facts of the error group: when, how often, and where the last event ran.
function Details({ error }: { error: ErrorGroup }) {
  return (
    <dl className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
      {listFacts(error).map(([label, value]) => (
        <div key={label} className="flex min-w-0 gap-2">
          <dt className="w-24 shrink-0 text-muted">{label}</dt>
          <dd className="min-w-0 truncate font-mono" title={value}>
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

// Each fact as a label and a value. A fact that the error does not have is left out.
function listFacts(error: ErrorGroup): [string, string][] {
  const facts: [string, string][] = [
    ['Source', SOURCE_LABEL[error.source]],
    ['Events', String(error.count)],
    ['First seen', `${timeAgo(error.first_seen)} (${new Date(error.first_seen).toLocaleString()})`],
    ['Last seen', `${timeAgo(error.last_seen)} (${new Date(error.last_seen).toLocaleString()})`],
  ];
  if (error.route) facts.push(['Route', error.route]);
  if (error.location) facts.push(['Raised in', error.location]);
  for (const [key, label] of CONTEXT_FACTS) {
    const value = error.context?.[key];
    if (value !== undefined && value !== '') facts.push([label, String(value)]);
  }
  if (error.resolved_at) facts.push(['Resolved', `${timeAgo(error.resolved_at)}${error.resolved_by ? ` by ${error.resolved_by}` : ''}`]);
  return facts;
}
