// The table of services, with a select that sets who owns each one.
import { Badge, Mono, Select, Table, Td, TextButton, Th, Tr } from '../../../components/ui';
import { bytes } from '../../../lib/format';
import type { ServerService, SuperadminOrg } from '../../../lib/types';
import { orgValue, ownerValue } from './use-services';

type TableProps = {
  services: ServerService[];
  orgs: SuperadminOrg[];
  isBusy: boolean;
  onOpen: (service: ServerService) => void;
  onOwner: (name: string, value: string) => void;
};

export function ServiceTable({ services, orgs, isBusy, onOpen, onOwner }: TableProps) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Service</Th>
          <Th className="hidden md:table-cell">Memory</Th>
          <Th className="hidden sm:table-cell">State</Th>
          <Th>Owner</Th>
        </tr>
      </thead>
      <tbody>
        {services.map((service) => (
          <Tr key={service.name}>
            <Td className="w-full max-w-0">
              <div className="flex items-center gap-2">
                <TextButton tone="strong" className="truncate" onClick={() => onOpen(service)}>
                  {service.name}
                </TextButton>
                {service.kind === 'process' ? <Badge>process</Badge> : null}
              </div>
              <Mono className="block truncate">{addressText(service)}</Mono>
            </Td>
            <Td className="hidden text-xs whitespace-nowrap text-muted tabular-nums md:table-cell">
              {service.memory_used != null ? bytes(service.memory_used) : '-'}
              {service.memory_limit != null ? ` of ${bytes(service.memory_limit)}` : ''}
            </Td>
            <Td className="hidden sm:table-cell">
              <StateBadge service={service} />
            </Td>
            <Td>
              <OwnerSelect service={service} orgs={orgs} isBusy={isBusy} onChange={(value) => onOwner(service.name, value)} />
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

export function StateBadge({ service }: { service: ServerService }) {
  return <Badge tone={service.state === 'running' ? 'ok' : 'warn'}>{service.state ?? 'unknown'}</Badge>;
}

type OwnerProps = { service: ServerService; orgs: SuperadminOrg[]; isBusy: boolean; onChange: (value: string) => void };

function OwnerSelect({ service, orgs, isBusy, onChange }: OwnerProps) {
  return (
    <Select
      aria-label={`Owner of ${service.name}`}
      className="w-36 min-w-36 sm:w-44"
      value={ownerValue(service)}
      disabled={isBusy}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="auto">{autoLabel(service)}</option>
      <option value="platform">Platform</option>
      <option value="infrastructure">Infrastructure</option>
      {orgs.map((org) => (
        <option key={org.id} value={orgValue(org.id)}>
          {org.name}
        </option>
      ))}
    </Select>
  );
}

// The first option names the owner that the labels give, when nobody set one.
function autoLabel(service: ServerService): string {
  if (service.set) return 'Auto';
  if (service.owner === null) return 'Unassigned';
  return `${ownerName(service)} (auto)`;
}

function ownerName({ owner, org }: ServerService): string {
  if (owner === 'org') return org?.name ?? 'Org';
  return owner === 'platform' ? 'Platform' : 'Infrastructure';
}

// Where the service answers: its domains, else its ports, else the compose project it is in.
function addressText({ domains, ports, project }: ServerService): string {
  if (domains.length) return domains.join(', ');
  if (ports.length) return `port ${ports.join(', ')}`;
  return project ?? '-';
}
