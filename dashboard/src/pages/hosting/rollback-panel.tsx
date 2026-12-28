// Deploys the last healthy deployment again, after a look at what the provider gets.
import { History } from 'lucide-react';
import { BusyIcon, Button, Code, FormActions, Spinner } from '../../components/ui';
import type { App } from '../../lib/types';
import { providerTitle, useProviders } from './providers';
import { ProviderRequest } from './shared';
import { useRollback } from './use-apps';

export function RollbackPanel({ prefix, app, onDone }: { prefix: string; app: App; onDone: () => void }) {
  const host = providerTitle(useProviders(prefix).data, app.provider);
  const { preview, rollback } = useRollback(prefix, app, onDone);
  const target = preview.data?.tag;
  return (
    <div className="space-y-4 rounded-lg border border-line p-4">
      {preview.isLoading ? (
        <div className="flex items-center gap-2 text-sm text-muted">
          <Spinner /> Finding the last healthy deployment
        </div>
      ) : null}
      {preview.data ? (
        <>
          <p className="text-sm text-pretty">
            Deploys <Code>{target ?? 'the previous tag'}</Code> again with the manifest it ran with
            {app.current_tag ? (
              <>
                , in place of <Code>{app.current_tag}</Code>
              </>
            ) : null}
            .
          </p>
          <ProviderRequest host={host} request={preview.data.request} />
        </>
      ) : null}
      <FormActions error={preview.error ?? rollback.error}>
        <Button variant="primary" disabled={!preview.isSuccess || rollback.isPending} onClick={() => rollback.mutate()}>
          <BusyIcon isBusy={rollback.isPending} icon={History} />
          Roll back{target ? ` to ${target}` : ''}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </div>
  );
}
