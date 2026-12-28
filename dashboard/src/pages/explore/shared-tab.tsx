// The Shared tab: the apps and the content that Platform keeps once for every org.
import { ErrorNote, PageSkeleton } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { SharedApps } from './shared-apps';
import { SharedContent } from './shared-content';
import { useSharedContent } from './use-shared';

export function SharedTab({ search }: { search: string }) {
  const { prefix } = useCurrentOrg();
  const content = useSharedContent(prefix);
  if (content.isLoading) return <PageSkeleton />;
  if (content.error || !content.data) return <ErrorNote error={content.error ?? 'No data'} />;
  return (
    <div className="space-y-4">
      <SharedApps prefix={prefix} search={search} />
      <SharedContent prefix={prefix} submodules={content.data.submodules} search={search} />
    </div>
  );
}
