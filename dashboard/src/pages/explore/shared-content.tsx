// The shared sub-modules, such as the ASU knowledge pages: what each one brings, who pays, and the subscription.
import { Layers, Plus } from 'lucide-react';
import { AsuSignIn } from '../../components/asu-signin';
import { Tooltip } from '../../components/tooltip';
import { Badge, BusyIcon, Button, Card, EmptyState, ErrorNote } from '../../components/ui';
import { count, timeAgo } from '../../lib/format';
import { PAID_BY } from '../../lib/limits';
import { useModuleCatalog } from '../../lib/queries';
import { matchesSearch } from '../../lib/search';
import type { CatalogModule, Submodule } from '../../lib/types';
import { useSubscription } from './use-shared';

// The sub-module that the ASU sign-in belongs to, and the switch that turns the sign-in on.
const ASU_CONTENT = 'knowledge.asu';
const ASU_SIGN_IN = 'knowledge.asu_signin';

export function SharedContent({ prefix, submodules, search }: { prefix: string; submodules: Submodule[]; search: string }) {
  const catalog = useModuleCatalog(prefix);
  const change = useSubscription(prefix);
  const modules = catalog.data?.modules ?? [];
  const signIn = modules.flatMap((module) => module.submodules).find((submodule) => submodule.key === ASU_SIGN_IN);
  const found = submodules.filter(({ title, description, key }) => matchesSearch(search, [title, description, key]));
  return (
    <>
      <h2 className="text-xs font-medium tracking-wide text-muted uppercase">Content</h2>
      {change.error ? <ErrorNote error={change.error} /> : null}
      {found.length ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {found.map((submodule) => (
            <SubmoduleCard
              key={submodule.key}
              prefix={prefix}
              submodule={submodule}
              modules={modules}
              hasSignIn={submodule.key === ASU_CONTENT && Boolean(signIn?.enabled)}
              isBusy={change.isPending && change.variables.name === submodule.name}
              onSubscribe={(isOn) => change.mutate({ name: submodule.name, isOn })}
            />
          ))}
        </div>
      ) : (
        <Card>
          <EmptyState icon={Layers} title="No shared content matches">
            Clear the search to see all shared content.
          </EmptyState>
        </Card>
      )}
    </>
  );
}

type SubmoduleCardProps = {
  prefix: string;
  submodule: Submodule;
  // The catalog, for the titles of the features that read the sub-module.
  modules: CatalogModule[];
  hasSignIn: boolean;
  isBusy: boolean;
  onSubscribe: (isOn: boolean) => void;
};

function SubmoduleCard({ prefix, submodule, modules, hasSignIn, isBusy, onSubscribe }: SubmoduleCardProps) {
  return (
    <Card className="flex flex-col p-4" data-submodule={submodule.key}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold">{submodule.title}</h3>
          <p className="mt-1 line-clamp-2 text-sm text-pretty text-muted">{submodule.description}</p>
        </div>
        {submodule.subscribed ? <Badge tone="ok">Subscribed</Badge> : null}
      </div>
      <Parts submodule={submodule} />
      <Readers submodule={submodule} modules={modules} />
      {hasSignIn && submodule.subscribed ? <AsuSignIn prefix={prefix} /> : null}
      <div className="mt-auto flex items-center justify-between gap-3 pt-4">
        <span className="text-xs text-muted tabular-nums">
          {submodule.subscribers} {submodule.subscribers === 1 ? 'org' : 'orgs'}
          {submodule.last_crawl ? ` · crawled ${timeAgo(submodule.last_crawl)}` : ''}
        </span>
        {submodule.subscribed ? (
          <Button variant="ghost" size="sm" disabled={isBusy} onClick={() => onSubscribe(false)}>
            <BusyIcon isBusy={isBusy} /> Unsubscribe
          </Button>
        ) : (
          <Button size="sm" disabled={isBusy} onClick={() => onSubscribe(true)}>
            <BusyIcon isBusy={isBusy} icon={Plus} className="size-3.5" /> Subscribe
          </Button>
        )}
      </div>
    </Card>
  );
}

const PART_NAMES = { pages: ['page', 'pages'], queries: ['live query', 'live queries'], feeds: ['feed', 'feeds'] } as const;

// What a shared sub-module brings, and who pays for each part.
function Parts({ submodule }: { submodule: Submodule }) {
  if (!submodule.parts.length) return <p className="mt-3 text-xs text-muted">No parts yet</p>;
  return (
    <div className="mt-3 flex flex-wrap gap-1.5">
      {submodule.parts.map((part) => {
        const [one, many] = PART_NAMES[part.kind];
        const payer = PAID_BY[part.paid_by];
        return (
          <Tooltip key={part.kind} label={payer.text} side="top">
            <Badge tone={part.paid_by === 'shared' ? 'ok' : 'muted'}>
              {count(part.count)} {part.count === 1 ? one : many} · {payer.title.toLowerCase()}
            </Badge>
          </Tooltip>
        );
      })}
    </div>
  );
}

// The features that read the sub-module. One that is off says so.
function Readers({ submodule, modules }: { submodule: Submodule; modules: CatalogModule[] }) {
  if (!submodule.modules.length) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5" aria-label="Features that read it">
      {submodule.modules.map((name) => {
        const module = modules.find((candidate) => candidate.name === name);
        return (
          <Badge key={name} tone={module?.enabled ? 'active' : 'muted'}>
            {module?.title ?? name}
            {module && !module.enabled ? ' (off)' : ''}
          </Badge>
        );
      })}
    </div>
  );
}
