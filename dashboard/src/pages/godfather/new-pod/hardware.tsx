// The hardware part of the new pod form: a GPU type from RunPod's stock, or a CPU flavor.
import { useQuery } from '@tanstack/react-query';
import { Cpu, Gpu } from 'lucide-react';
import { useEffect } from 'react';
import { cx, Field, Input, Select } from '../../../components/ui';
import { api } from '../../../lib/api';
import type { Form } from '../../../lib/draft';
import type { GpuType } from '../../../lib/types';
import { godfatherPath } from '../shared';
import type { PodDraft } from './draft';

// Suggestions for the text fields, for when RunPod's own list did not load.
const GPUS = [
  'NVIDIA RTX A4000',
  'NVIDIA RTX A5000',
  'NVIDIA RTX A6000',
  'NVIDIA A40',
  'NVIDIA L4',
  'NVIDIA L40S',
  'NVIDIA GeForce RTX 4090',
  'NVIDIA RTX 6000 Ada Generation',
  'NVIDIA A100 80GB PCIe',
  'NVIDIA H100 80GB HBM3',
];
const CPUS = ['cpu3c', 'cpu3g', 'cpu3m', 'cpu5c', 'cpu5g', 'cpu5m'];
const VCPU_COUNTS = ['2', '4', '8', '16'];

const STOCK: Record<GpuType['availability'], string> = { HIGH: 'in stock', MEDIUM: 'in stock', LOW: 'low stock', NONE: 'none free' };

export function HardwareFields({ prefix, form }: { prefix: string; form: Form<PodDraft> }) {
  const { draft, setDraft, set } = form;
  return (
    <fieldset className="space-y-3">
      <legend className="mb-1.5 text-sm font-medium">Hardware</legend>
      <div role="radiogroup" aria-label="Hardware" className="grid gap-2 sm:grid-cols-2">
        <Choice
          checked={!draft.isCpu}
          onPick={() => setDraft({ ...draft, isCpu: false })}
          icon={Gpu}
          title="GPU"
          hint="One GPU, for training and inference"
        />
        <Choice
          checked={draft.isCpu}
          onPick={() => setDraft({ ...draft, isCpu: true })}
          icon={Cpu}
          title="CPU only"
          hint="Cheaper, for labs that need no GPU"
        />
      </div>
      <div className="grid gap-5 sm:grid-cols-2">
        {draft.isCpu ? <CpuFields form={form} /> : <GpuField prefix={prefix} form={form} />}
        <Field label="Cloud" hint="Secure cloud costs more and runs in data centers">
          <Select value={draft.cloud} onChange={set('cloud')}>
            <option value="COMMUNITY">Community cloud</option>
            <option value="SECURE">Secure cloud</option>
          </Select>
        </Field>
      </div>
      <Suggestions id="gpu-types" values={GPUS} />
      <Suggestions id="cpu-flavors" values={CPUS} />
    </fieldset>
  );
}

function Choice({
  checked,
  onPick,
  icon: Icon,
  title,
  hint,
}: {
  checked: boolean;
  onPick: () => void;
  icon: typeof Cpu;
  title: string;
  hint: string;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={checked}
      onClick={onPick}
      className={cx(
        'flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 text-left text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
        checked ? 'border-fg/40 bg-panel-2' : 'border-line hover:bg-panel-2/50',
      )}
    >
      <Icon className="mt-0.5 size-4 shrink-0 text-muted" />
      <span className="min-w-0">
        <span className="block font-medium">{title}</span>
        <span className="mt-0.5 block text-xs text-muted">{hint}</span>
      </span>
    </button>
  );
}

function CpuFields({ form: { draft, set } }: { form: Form<PodDraft> }) {
  return (
    <div className="grid grid-cols-2 gap-3">
      <Field label="CPU flavor" hint="A RunPod CPU flavor id">
        <Input value={draft.cpuFlavor} onChange={set('cpuFlavor')} list="cpu-flavors" className="font-mono text-xs" />
      </Field>
      <Field label="vCPUs">
        <Select value={draft.vcpus} onChange={set('vcpus')}>
          {VCPU_COUNTS.map((vcpus) => (
            <option key={vcpus} value={vcpus}>
              {vcpus}
            </option>
          ))}
        </Select>
      </Field>
    </div>
  );
}

// A select of RunPod's stock. Without the list it is a text field, so a pod can still be made.
function GpuField({ prefix, form: { draft, setDraft, set } }: { prefix: string; form: Form<PodDraft> }) {
  const gpus = useGpuTypes(prefix, draft.cloud ?? 'COMMUNITY');
  const inStock = (gpus.data ?? []).filter((gpu) => gpu.availability !== 'NONE');
  const firstInStock = inStock[0]?.id;
  const isChosenInStock = inStock.some((gpu) => gpu.id === draft.gpu);

  // Moves the choice to the first GPU in stock when the chosen one has none free on this cloud
  useEffect(() => {
    if (firstInStock && !isChosenInStock) setDraft((current) => ({ ...current, gpu: firstInStock }));
  }, [firstInStock, isChosenInStock, setDraft]);

  let hint = 'A RunPod GPU type id';
  if (gpus.isLoading) hint = 'Checking RunPod stock';
  else if (gpus.data) hint = stockHint(inStock.length, gpus.data.length);

  if (!gpus.data?.length) {
    return (
      <Field label="GPU type" hint={hint}>
        <Input value={draft.gpu} onChange={set('gpu')} list="gpu-types" />
      </Field>
    );
  }
  const isListed = gpus.data.some((gpu) => gpu.id === draft.gpu);
  return (
    <Field label="GPU type" hint={hint}>
      <Select value={draft.gpu} onChange={set('gpu')} aria-label="GPU type">
        {isListed ? null : <option value={draft.gpu}>{draft.gpu}</option>}
        {gpus.data.map((gpu) => (
          <option key={gpu.id} value={gpu.id} disabled={gpu.availability === 'NONE'}>
            {gpuLabel(gpu)}
          </option>
        ))}
      </Select>
    </Field>
  );
}

// RunPod's GPU types for the cloud, with stock. Types with none free stay listed but cannot be picked.
function useGpuTypes(prefix: string, cloud: string) {
  return useQuery({
    queryKey: ['godfather', prefix, 'gpu-types', cloud],
    queryFn: () => api<{ gpu_types: GpuType[] }>(`${godfatherPath(prefix)}/gpu-types?cloud=${cloud}`).then((body) => body.gpu_types),
    staleTime: 60_000,
  });
}

function stockHint(inStock: number, total: number): string {
  if (!inStock) return 'No GPU is free on this cloud now. Try the other cloud or CPU only.';
  return `${inStock} of ${total} types in stock on this cloud now`;
}

export function gpuLabel(gpu: GpuType): string {
  const parts = [gpu.name];
  if (gpu.memory) parts.push(`${gpu.memory} GB`);
  if (gpu.price != null) parts.push(`$${gpu.price.toFixed(2)}/hr`);
  parts.push(STOCK[gpu.availability]);
  return parts.join(' · ');
}

function Suggestions({ id, values }: { id: string; values: string[] }) {
  return (
    <datalist id={id}>
      {values.map((value) => (
        <option key={value} value={value} />
      ))}
    </datalist>
  );
}
