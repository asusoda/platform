// The Uptime page: the monitors of the org, how many are up or down, and the form to add or change one.
import { HeartPulse, Plus } from 'lucide-react';
import { useState } from 'react';
import { Button, Card, CardHeader, Dialog, EmptyState, ErrorAbove, ListBody, PageHeader, Stat, StatGrid } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import type { UptimeMonitor } from '../../lib/types';
import { MonitorForm } from './monitor-form';
import { MonitorTable } from './monitor-table';
import { useMonitorActions, useMonitors } from './use-monitors';

export function UptimePage() {
  const { prefix } = useCurrentOrg();
  // null: closed; 'new': a new monitor; a monitor: edit it
  const [editing, setEditing] = useState<UptimeMonitor | 'new' | null>(null);
  const monitors = useMonitors(prefix);
  const actions = useMonitorActions(prefix);
  const list = monitors.data?.monitors ?? [];
  const close = () => setEditing(null);
  const newButton = (
    <Button variant="primary" onClick={() => setEditing('new')}>
      <Plus className="size-4" /> New monitor
    </Button>
  );

  return (
    <>
      <PageHeader action={newButton} />
      {list.length ? <MonitorStats monitors={list} /> : null}
      <ErrorAbove error={monitors.error ?? actions.error} />
      <Card>
        <CardHeader title="Monitors" />
        <ListBody
          loading={monitors.isLoading}
          isEmpty={!list.length}
          empty={<EmptyState icon={HeartPulse} title="No monitors" action={newButton} />}
        >
          <MonitorTable monitors={list} actions={actions} onEdit={setEditing} />
        </ListBody>
      </Card>
      <Dialog open={editing !== null} onClose={close} title={editing === 'new' ? 'New monitor' : `Edit ${editing?.name ?? ''}`}>
        {editing ? <MonitorForm prefix={prefix} monitor={editing === 'new' ? null : editing} onDone={close} /> : null}
      </Dialog>
    </>
  );
}

function MonitorStats({ monitors }: { monitors: UptimeMonitor[] }) {
  const active = monitors.filter((monitor) => monitor.enabled);
  return (
    <StatGrid className="mb-6">
      <Stat label="Up" value={active.filter((monitor) => monitor.state === 'up').length} />
      <Stat label="Down" value={active.filter((monitor) => monitor.state === 'down').length} />
      <Stat label="Paused" value={monitors.length - active.length} />
      <Stat label="Monitors" value={monitors.length} />
    </StatGrid>
  );
}
