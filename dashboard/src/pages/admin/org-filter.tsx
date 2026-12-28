// The select of an admin list that keeps only the rows of one org.
import type { ReactNode } from 'react';
import { Select } from '../../components/ui';
import { useAdminOrgs } from './use-orgs';

// value is the prefix of the org, or empty for every org. children are the options before the orgs.
type FilterProps = { value: string; onChange: (value: string) => void; children: ReactNode };

export function OrgFilter({ value, onChange, children }: FilterProps) {
  const prefixes = (useAdminOrgs().data ?? []).map((org) => org.prefix).sort();
  return (
    <Select value={value} onChange={(event) => onChange(event.target.value)} aria-label="Filter by org" className="w-44 sm:w-52">
      {children}
      {prefixes.map((prefix) => (
        <option key={prefix} value={prefix}>
          {prefix}
        </option>
      ))}
    </Select>
  );
}
