// The filter by module above a list. It shows only when the list has rows of more than one module.
import { cx, Select } from '../../components/ui';
import { moduleLabel } from '../../lib/modules';

type FilterProps = {
  modules: string[];
  // '' shows every module.
  value: string;
  onChange: (module: string) => void;
  label: string;
  allLabel: string;
  className?: string;
};

export function ModuleFilter({ modules, value, onChange, label, allLabel, className }: FilterProps) {
  if (modules.length < 2) return null;
  return (
    <Select value={value} onChange={(event) => onChange(event.target.value)} aria-label={label} className={cx(className, 'h-8 w-40! text-xs')}>
      <option value="">{allLabel}</option>
      {modules.map((module) => (
        <option key={module} value={module}>
          {moduleLabel(module)}
        </option>
      ))}
    </Select>
  );
}
