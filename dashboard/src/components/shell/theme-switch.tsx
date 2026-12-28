// Picks the theme of the dashboard: system, light or dark.
import { Monitor, Moon, Sun } from 'lucide-react';
import { type Theme, useTheme } from '../../lib/theme';
import { Tooltip } from '../tooltip';
import { cx } from '../ui';
import { itemClass, quietItem } from './styles';

const THEMES: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: 'system', label: 'System theme', icon: Monitor },
  { value: 'light', label: 'Light theme', icon: Sun },
  { value: 'dark', label: 'Dark theme', icon: Moon },
];

// The three themes next to each other, for the open sidebar.
export function ThemeSwitch() {
  const [theme, setTheme] = useTheme();
  return (
    <div role="radiogroup" aria-label="Theme" className="flex items-center gap-0.5 rounded-full border border-line p-0.5">
      {THEMES.map(({ value, label, icon: Icon }) => (
        <Tooltip key={value} label={label} side="top">
          <button
            type="button"
            role="radio"
            aria-checked={theme === value}
            aria-label={label}
            onClick={() => setTheme(value)}
            className={cx(
              'flex size-6 cursor-pointer items-center justify-center rounded-full transition-colors duration-150',
              theme === value ? 'bg-panel-2 text-fg shadow-xs' : 'text-muted hover:text-fg',
            )}
          >
            <Icon className="size-3.5" />
          </button>
        </Tooltip>
      ))}
    </div>
  );
}

// One button that moves to the next theme, for the rail.
export function ThemeCycle() {
  const [theme, setTheme] = useTheme();
  const index = THEMES.findIndex((option) => option.value === theme);
  const { label, icon: Icon } = THEMES[index];
  const next = THEMES[(index + 1) % THEMES.length];
  return (
    <Tooltip label={`${label}. Select for ${next.label.toLowerCase()}`}>
      <button type="button" aria-label={`${label}. Change theme`} onClick={() => setTheme(next.value)} className={cx(itemClass, quietItem, 'w-10 cursor-pointer')}>
        <Icon className="size-4 shrink-0" />
      </button>
    </Tooltip>
  );
}
