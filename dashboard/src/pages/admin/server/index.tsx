// The server's load, memory and disk, the database, the API container, the bot and the job queue.
import { Activity, Bot, Clock, Cpu, Database, HardDrive, ListTodo, MemoryStick } from 'lucide-react';
import { Card, CardHeader, ErrorNote, PageHeader, PageSkeleton, Stat, StatGrid } from '../../../components/ui';
import { bytes, elapsed } from '../../../lib/format';
import type { ServerHealth } from '../../../lib/types';
import { BotBadge, Fact, loadText, memoryUsed, percentText, queueText, useServerHealth } from './health';

export function ServerPage() {
  const { data: health, error, isLoading } = useServerHealth();
  return (
    <>
      <PageHeader />
      {error ? <ErrorNote error={error} /> : null}
      {isLoading ? <PageSkeleton stats /> : null}
      {health ? (
        <div className="space-y-6">
          <HostStats health={health} />
          <Processes health={health} />
        </div>
      ) : null}
    </>
  );
}

function HostStats({ health }: { health: ServerHealth }) {
  const { cpus, load, memory, disk } = health;
  const used = memoryUsed(health);
  const allLoads = load ? load.map((value) => value.toFixed(2)).join(' / ') : '-';
  return (
    <StatGrid>
      <Stat
        label="Load (1 min)"
        value={loadText(health)}
        sub={cpus ? `${cpus} CPUs, ${allLoads}` : undefined}
        icon={<Cpu className="size-4" />}
      />
      <Stat
        label="Memory"
        value={percentText(used, memory?.total)}
        sub={memory ? `${bytes(used ?? 0)} of ${bytes(memory.total)}` : undefined}
        icon={<MemoryStick className="size-4" />}
      />
      <Stat
        label="Disk"
        value={percentText(disk?.used, disk?.total)}
        sub={disk ? `${bytes(disk.free)} free of ${bytes(disk.total)}` : undefined}
        icon={<HardDrive className="size-4" />}
      />
      <Stat
        label="Database"
        value={health.database_bytes != null ? bytes(health.database_bytes) : '-'}
        sub={health.database}
        icon={<Database className="size-4" />}
      />
    </StatGrid>
  );
}

function Processes({ health }: { health: ServerHealth }) {
  const { container, uptime_seconds: serverUptime } = health;
  return (
    <Card>
      <CardHeader title="Processes" />
      <dl className="grid grid-cols-1 gap-x-8 gap-y-3 p-4 text-sm sm:grid-cols-2">
        <Fact label="API container" icon={Activity}>
          {container.memory_used != null ? bytes(container.memory_used) : '-'}
          {container.memory_limit != null ? ` of ${bytes(container.memory_limit)}` : ', no memory cap'}
          {container.cpu_limit != null ? `, ${container.cpu_limit} CPUs` : ''}
        </Fact>
        <Fact label="Up" icon={Clock}>
          API {elapsed(container.process_uptime_seconds)}
          {serverUptime != null ? `, server ${elapsed(serverUptime)}` : ''}
        </Fact>
        <Fact label="Discord bot" icon={Bot}>
          <BotBadge isReady={health.bot_ready} />
        </Fact>
        <Fact label="Jobs" icon={ListTodo}>
          {queueText(health)}
        </Fact>
      </dl>
    </Card>
  );
}
