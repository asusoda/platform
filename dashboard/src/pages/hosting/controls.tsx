// Restart, and Stop or Start, for a deployed app.
import { Play, RotateCw, Square } from 'lucide-react';
import { BusyIcon, Button, ErrorNote } from '../../components/ui';
import type { App, RunPodPod, ServerPod } from '../../lib/types';
import { useAppPod, useRunAction } from './use-apps';

export function RunControls({ prefix, app }: { prefix: string; app: App }) {
  const pod = useAppPod(prefix, app).data?.pod;
  const run = useRunAction(prefix, app.name);
  if (!app.pod_id) return null;
  const isRunning = pod ? isPodRunning(pod) : false;
  const isBusyWith = (...actions: string[]) => run.isPending && actions.includes(run.variables);
  return (
    <>
      <Button onClick={() => run.mutate('restart')} disabled={run.isPending} title="Restart the app">
        <BusyIcon isBusy={isBusyWith('restart')} icon={RotateCw} /> Restart
      </Button>
      <Button onClick={() => run.mutate(isRunning ? 'stop' : 'start')} disabled={run.isPending || !pod}>
        <BusyIcon isBusy={isBusyWith('stop', 'start')} icon={isRunning ? Square : Play} /> {isRunning ? 'Stop' : 'Start'}
      </Button>
      {run.error ? (
        <div className="basis-full">
          <ErrorNote error={run.error} />
        </div>
      ) : null}
    </>
  );
}

// A container of This server has a state, a RunPod pod has a status.
function isPodRunning(pod: RunPodPod | ServerPod): boolean {
  const state = 'state' in pod ? pod.state : pod.status;
  return String(state ?? '').toLowerCase() === 'running';
}
