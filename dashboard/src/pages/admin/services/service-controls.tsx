// Restart, Stop or Start, and the logs of one service.
import { Play, RotateCw, Square } from 'lucide-react';
import { LogsView } from '../../../components/logs';
import { BusyIcon, Button, ErrorNote } from '../../../components/ui';
import type { ServerService } from '../../../lib/types';
import { StateBadge } from './service-table';
import { serviceLogsPath, useServiceAction } from './use-services';

export function ServiceControls({ service }: { service: ServerService }) {
  const action = useServiceAction(service);
  const isRunning = service.state === 'running';
  const isRestarting = action.isPending && action.variables === 'restart';
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <StateBadge service={service} />
        <Button className="ml-auto" onClick={() => action.mutate('restart')} disabled={action.isPending}>
          <BusyIcon isBusy={isRestarting} icon={RotateCw} /> Restart
        </Button>
        <Button onClick={() => action.mutate(isRunning ? 'stop' : 'start')} disabled={action.isPending}>
          {isRunning ? <Square className="size-4" /> : <Play className="size-4" />} {isRunning ? 'Stop' : 'Start'}
        </Button>
      </div>
      {action.error ? <ErrorNote error={action.error} /> : null}
      <LogsView url={serviceLogsPath(service)} />
    </div>
  );
}
