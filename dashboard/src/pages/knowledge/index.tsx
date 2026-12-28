// The knowledge that the agents of the org search: its sources, a test search, and the forms that change it.
import { Plus, SlidersHorizontal, Upload } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Button, Dialog, ErrorAbove, Mono, Notice, PageHeader, Stat, StatGrid } from '../../components/ui';
import { compact, count } from '../../lib/format';
import { useCurrentOrg } from '../../lib/org';
import type { KnowledgeSource } from '../../lib/types';
import { CrawlForm, RunCrawl } from './crawl';
import { TestSearch } from './search';
import { KnowledgeSettingsForm } from './settings';
import { useRefreshKnowledge } from './shared';
import { DomainFilter, SourcesCard } from './sources-card';
import { UploadForm } from './upload';
import { type SourceTotals, useSourceChanges, useSourceFilter, useSources, useSourceTotals } from './use-sources';

export function KnowledgePage() {
  const { prefix } = useCurrentOrg();
  const refresh = useRefreshKnowledge(prefix);
  const { sources, canPublish, isLoaded, isLoading, error, watch } = useSources(prefix);
  const totals = useSourceTotals(sources);
  const filter = useSourceFilter(sources);
  const changes = useSourceChanges(prefix);
  const [editing, setEditing] = useState<KnowledgeSource | 'new' | null>(null);
  const [running, setRunning] = useState<KnowledgeSource | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isTuning, setIsTuning] = useState(false);
  const [notice, setNotice] = useState<ReactNode>(null);

  const onSettingsDone = (message: string | null) => {
    setIsTuning(false);
    if (!message) return;
    setNotice(message);
    watch();
  };
  const onRunDone = (key: string, queued: boolean) => {
    setRunning(null);
    if (!queued) return;
    setNotice(
      <>
        Queued a crawl of <Mono className="text-fg">{key}</Mono>. The row updates when it ends.
      </>,
    );
    watch();
    refresh();
  };

  const addButtons = (
    <>
      <Button onClick={() => setIsUploading(true)}>
        <Upload className="size-4" /> Upload
      </Button>
      <Button variant="primary" onClick={() => setEditing('new')}>
        <Plus className="size-4" /> Add crawl
      </Button>
    </>
  );

  return (
    <>
      <PageHeader
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="ghost" onClick={() => setIsTuning(true)} aria-label="Search settings" title="Search settings">
              <SlidersHorizontal className="size-4" /> <span className="hidden sm:inline">Search settings</span>
            </Button>
            {addButtons}
          </div>
        }
      />
      <SourceStats total={sources.length} totals={totals} isLoaded={isLoaded} />
      {notice ? <Notice onDismiss={() => setNotice(null)}>{notice}</Notice> : null}
      <ErrorAbove error={error ?? changes.error} />
      {totals.domains.length > 1 ? (
        <DomainFilter total={sources.length} domains={totals.domains} value={filter.domain} onChange={filter.setDomain} />
      ) : null}
      <SourcesCard
        prefix={prefix}
        sources={sources}
        filter={filter}
        categories={totals.categories}
        isLoaded={isLoaded}
        isLoading={isLoading}
        addButtons={addButtons}
        changes={changes}
        onRun={setRunning}
        onEdit={setEditing}
      />
      <TestSearch prefix={prefix} categories={totals.categories} />

      <Dialog open={editing !== null} onClose={() => setEditing(null)} title={isSource(editing) ? `Edit ${editing.key}` : 'Add crawl'} wide>
        <CrawlForm
          prefix={prefix}
          source={isSource(editing) ? editing : null}
          categories={totals.categories}
          canPublish={canPublish}
          onDone={() => setEditing(null)}
        />
      </Dialog>
      <Dialog open={isUploading} onClose={() => setIsUploading(false)} title="Upload documents" wide>
        <UploadForm
          prefix={prefix}
          categories={totals.categories}
          canPublish={canPublish}
          onUploaded={refresh}
          onCancel={() => setIsUploading(false)}
        />
      </Dialog>
      <Dialog open={isTuning} onClose={() => setIsTuning(false)} title="Search settings" wide>
        <KnowledgeSettingsForm prefix={prefix} onDone={onSettingsDone} />
      </Dialog>
      <Dialog open={running !== null} onClose={() => setRunning(null)} title={running ? `Run ${running.key}` : 'Run crawl'}>
        {running ? <RunCrawl prefix={prefix} source={running} onDone={(queued) => onRunDone(running.key, queued)} /> : null}
      </Dialog>
    </>
  );
}

const isSource = (editing: KnowledgeSource | 'new' | null): editing is KnowledgeSource => editing !== null && editing !== 'new';

function SourceStats({ total, totals, isLoaded }: { total: number; totals: SourceTotals; isLoaded: boolean }) {
  const show = (value: ReactNode) => (isLoaded ? value : '-');
  return (
    <StatGrid className="mb-6">
      <Stat label="Sources" value={show(count(total))} />
      <Stat label="Crawled on a schedule" value={show(count(totals.crawled))} />
      <Stat label="Failing crawls" value={<span className={totals.failing ? 'text-bad' : undefined}>{show(totals.failing)}</span>} />
      <Stat label="Indexed passages" value={show(compact(totals.passages))} />
    </StatGrid>
  );
}
