// One feed: what it reads, how its last run went, and its switch and buttons.
import { History, Play } from 'lucide-react';
import { Badge, Button, DeleteButton, Dot, Switch } from '../../components/ui';
import { type Tone, timeAgo } from '../../lib/format';
import type { Feed } from '../../lib/types';
import type { useFeedActions } from './use-feeds';

export function FeedRow({ feed, actions, onHistory }: { feed: Feed; actions: ReturnType<typeof useFeedActions>; onHistory: () => void }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-4 py-3 last:border-0">
      <Dot tone={feedTone(feed)} />
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 items-center gap-2 text-sm font-medium">
          <span className="truncate">{feed.key}</span>
          <Badge className="font-mono font-normal">{feed.kind === 'github_jobs' ? String(feed.config.repo ?? '') : 'hackathons'}</Badge>
        </div>
        <div className="mt-0.5 truncate text-xs text-muted">
          {feed.last_error ? (
            <span className="text-bad">{feed.last_error}</span>
          ) : (
            `every ${feed.every_hours}h · last run ${timeAgo(feed.last_run_at)} · ${feed.posted} posted`
          )}
        </div>
      </div>
      <div className="flex items-center gap-1">
        <Switch checked={feed.enabled} onChange={() => actions.toggle.mutate(feed)} label={`Feed ${feed.key} on`} />
        <Button variant="ghost" size="icon" title="History" aria-label={`History of ${feed.key}`} onClick={onHistory}>
          <History className="size-4" />
        </Button>
        <Button variant="ghost" size="icon" title="Run now" aria-label={`Run ${feed.key} now`} onClick={() => actions.run.mutate(feed)}>
          <Play className="size-4" />
        </Button>
        <DeleteButton label={`Delete ${feed.key}`} question={`Delete feed ${feed.key}?`} onDelete={() => actions.remove.mutate(feed)} />
      </div>
    </div>
  );
}

// A feed with no seeded_at has not finished its first run.
function feedTone(feed: Feed): Tone {
  if (!feed.enabled) return 'muted';
  if (feed.last_error) return 'bad';
  return feed.seeded_at ? 'ok' : 'warn';
}
