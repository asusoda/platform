// GitHub Actions runs of the org's repositories, and the form that lists the repositories.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, GitBranch } from 'lucide-react';
import { type FormEvent, useEffect, useState } from 'react';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  Dot,
  EmptyState,
  ErrorAbove,
  ErrorNote,
  Field,
  ListBody,
  SkeletonRows,
  Textarea,
} from '../../components/ui';
import { send } from '../../lib/api';
import { runTone, timeAgo } from '../../lib/format';
import { useCurrentOrg } from '../../lib/org';
import { useCi } from '../../lib/queries';
import type { CiRepo, CiRun } from '../../lib/types';

export function CiRuns() {
  const { prefix } = useCurrentOrg();
  const ci = useCi(prefix);
  const repos = ci.data?.repos;
  if (ci.isLoading) {
    return (
      <Card>
        <SkeletonRows rows={6} />
      </Card>
    );
  }
  return (
    <>
      <ErrorAbove error={ci.error} />
      <div className="grid gap-6">
        {repos?.map((repo) => (
          <RepoCard key={repo.repo} repo={repo} />
        ))}
        {repos?.length === 0 ? (
          <Card>
            <EmptyState icon={GitBranch} title="No repositories">
              List the repositories below to see their latest runs here.
            </EmptyState>
          </Card>
        ) : null}
        <RepoForm prefix={prefix} repos={repos} />
      </div>
    </>
  );
}

function RepoCard({ repo }: { repo: CiRepo }) {
  return (
    <Card>
      <CardHeader
        title={
          <a
            className="inline-flex items-center gap-1.5 font-mono text-[13px] hover:underline"
            href={`https://github.com/${repo.repo}/actions`}
            target="_blank"
            rel="noreferrer"
          >
            {repo.repo}
            <ExternalLink className="size-3 text-muted" />
          </a>
        }
      />
      <ListBody error={repo.error} isEmpty={!repo.runs.length} empty={<EmptyState>No runs.</EmptyState>}>
        {repo.runs.map((run, index) => (
          <RunRow key={`${run.url}-${index}`} run={run} />
        ))}
      </ListBody>
    </Card>
  );
}

function RunRow({ run }: { run: CiRun }) {
  const tone = runTone(run.status, run.conclusion);
  return (
    <a
      href={run.url ?? undefined}
      target="_blank"
      rel="noreferrer"
      className="flex min-h-12 items-center gap-3 border-b border-line px-4 py-2.5 transition-colors last:border-0 hover:bg-panel-2/50"
    >
      <Dot tone={tone} />
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm">{run.title}</div>
        <div className="mt-0.5 truncate text-xs text-muted">
          {run.workflow} · <span className="font-mono">{run.branch}</span> · {run.event}
        </div>
      </div>
      <Badge tone={tone}>{run.conclusion ?? run.status}</Badge>
      <span className="hidden w-16 text-right text-xs text-muted tabular-nums sm:block">{timeAgo(run.started_at)}</span>
    </a>
  );
}

// repos is undefined until the list loads. The text follows the saved list.
function RepoForm({ prefix, repos }: { prefix: string; repos: CiRepo[] | undefined }) {
  const [text, setText] = useState('');
  const save = useSaveRepos(prefix);
  useEffect(() => {
    if (repos) setText(repos.map((repo) => repo.repo).join('\n'));
  }, [repos]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(text.split(/[\s,]+/).filter(Boolean));
  };
  return (
    <Card>
      <CardHeader title="Repositories" hint="The repos that agents may change." />
      <form className="space-y-4 p-4" onSubmit={submit}>
        <Field label="One owner/name per line">
          <Textarea
            className="font-mono"
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder={'your-org/website\nyour-org/api'}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" disabled={save.isPending}>
            Save
          </Button>
          {save.error ? <ErrorNote error={save.error} /> : null}
        </div>
      </form>
    </Card>
  );
}

function useSaveRepos(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (repos: string[]) => send(`/api/dashboard/${prefix}/ci/repos`, 'PUT', { repos }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['ci', prefix] }),
  });
}
