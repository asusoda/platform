// The pod or the container that an app runs in: state, size, cost and image.
import type { ReactNode } from 'react';
import { Dot, ErrorNote, Mono, SkeletonRows } from '../../components/ui';
import { podTone } from '../../lib/format';
import type { App, RunPodPod, ServerPod } from '../../lib/types';
import { providerTitle, useProviders } from './providers';
import { Fact } from './shared';
import { useAppPod } from './use-apps';

export function PodStatus({ prefix, app }: { prefix: string; app: App }) {
  const host = providerTitle(useProviders(prefix).data, app.provider);
  const { data, error, isLoading } = useAppPod(prefix, app);
  const isOnServer = app.provider === 'server';
  if (!app.pod_id) {
    return <p className="text-sm text-muted">{isOnServer ? 'No container yet' : 'No pod yet'}. The first deploy creates it.</p>;
  }
  if (isLoading) return <SkeletonRows rows={1} />;
  if (error) return <ErrorNote error={error} />;
  if (!data?.pod) {
    return (
      <p className="text-sm text-muted">
        {host} has no pod <Mono>{app.pod_id}</Mono>. It was terminated; the next deploy creates a new one.
      </p>
    );
  }
  if (isOnServer) return <ContainerFacts container={data.pod as ServerPod} id={app.pod_id} />;
  return <PodFacts pod={data.pod as RunPodPod} id={app.pod_id} />;
}

// A container of This server: state, caps, published ports and image.
function ContainerFacts({ container, id }: { container: ServerPod; id: string }) {
  const status = container.state.toUpperCase() === 'RUNNING' ? 'RUNNING' : 'EXITED';
  const ports = container.ports.map((port) => `${port.host} > ${port.container}`).join(', ');
  return (
    <FactGrid image={container.image}>
      <StatusFact status={status} text={container.state} />
      <Fact label="Cap">{`${container.memory_mb} MB, ${container.cpus} CPU`}</Fact>
      <Fact label="Ports">{ports || '-'}</Fact>
      <Fact label="Container">
        <Mono className="text-fg">{id}</Mono>
      </Fact>
    </FactGrid>
  );
}

function PodFacts({ pod, id }: { pod: RunPodPod; id: string }) {
  const status = pod.status ?? 'UNKNOWN';
  return (
    <FactGrid image={pod.image}>
      <StatusFact status={status} text={status.toLowerCase()} />
      <Fact label="Machine">{machineText(pod)}</Fact>
      <Fact label="Cost">{Number.isFinite(pod.cost) ? `$${pod.cost!.toFixed(2)}/hr` : '-'}</Fact>
      <Fact label="Pod ID">
        <Mono className="text-fg">{id}</Mono>
      </Fact>
    </FactGrid>
  );
}

// Four facts in a row, and the image on a row of its own because its name is long.
function FactGrid({ image, children }: { image?: string | null; children: ReactNode }) {
  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
      {children}
      {image ? (
        <div className="col-span-2 sm:col-span-4">
          <Fact label="Image">
            <Mono className="text-fg" title={image}>
              {image}
            </Mono>
          </Fact>
        </div>
      ) : null}
    </div>
  );
}

function StatusFact({ status, text }: { status: string; text: string }) {
  return (
    <Fact label="Status">
      <span className="inline-flex items-center gap-2">
        <Dot tone={podTone(status)} />
        {text}
      </span>
    </Fact>
  );
}

// Such as "2 x NVIDIA RTX A5000" or "cpu3c, 4 vCPUs".
function machineText({ gpu, cpu }: RunPodPod): string {
  if (gpu?.id) return gpu.count && gpu.count > 1 ? `${gpu.count} x ${gpu.id}` : gpu.id;
  if (cpu?.id) return cpu.vcpuCount ? `${cpu.id}, ${cpu.vcpuCount} vCPUs` : cpu.id;
  return '-';
}
