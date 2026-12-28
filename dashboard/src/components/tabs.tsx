// Tabs that keep the open one in the URL.
import { type KeyboardEvent, type ReactNode, type RefObject, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router';
import { cx } from './ui';

// How far an arrow key moves in a row of tabs.
const ARROW_STEPS: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1 };

export type Tab<T extends string> = { id: T; label: string };

// The tab named by the ?tab= query parameter, and a function to change it. The first tab has no parameter.
// aliases maps an old ?tab= value to the tab that replaced it, so old links still open the right tab.
export function useTabParam<T extends string>(tabs: readonly Tab<T>[], aliases: Record<string, T> = {}): [T, (id: T) => void] {
  const [params, setParams] = useSearchParams();
  const first = tabs[0].id;
  const asked = params.get('tab') ?? '';
  const tab = tabs.find((candidate) => candidate.id === (aliases[asked] ?? asked))?.id ?? first;
  return [tab, (id: T) => setParams(id === first ? {} : { tab: id }, { replace: true })];
}

// A row of tabs with an underline under the open one. The underline slides to the tab that opens.
// Arrow keys move between tabs. extra adds content after a label, such as a count. action sits at the right end of
// the row, such as a search field or a filter.
export function TabBar<T extends string>({
  label,
  tabs,
  value,
  onChange,
  extra,
  action,
}: {
  label: string;
  tabs: readonly Tab<T>[];
  value: T;
  onChange: (id: T) => void;
  extra?: (id: T) => ReactNode;
  action?: ReactNode;
}) {
  const list = useRef<HTMLDivElement>(null);
  const { underline, canSlide } = useUnderline(list, value, tabs);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = ARROW_STEPS[event.key];
    if (!step) return;
    const index = tabs.findIndex((tab) => tab.id === value);
    const next = tabs[(index + step + tabs.length) % tabs.length];
    onChange(next.id);
    list.current?.querySelector<HTMLElement>(`[data-tab="${next.id}"]`)?.focus();
  };

  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-x-4 border-b border-line">
      <div ref={list} role="tablist" aria-label={label} onKeyDown={onKeyDown} className="relative flex min-w-0 gap-1 overflow-x-auto">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            data-tab={tab.id}
            aria-selected={value === tab.id}
            tabIndex={value === tab.id ? 0 : -1}
            onClick={() => onChange(tab.id)}
            className={cx(
              'my-1 flex h-8 shrink-0 cursor-pointer items-center rounded-md px-3 text-sm whitespace-nowrap transition-colors duration-150 hover:bg-panel-2/70',
              value === tab.id ? 'font-medium text-fg' : 'text-muted hover:text-fg',
            )}
          >
            {tab.label}
            {extra?.(tab.id)}
          </button>
        ))}
        <span
          aria-hidden
          className={cx(
            'absolute bottom-0 left-0 h-0.5 rounded-full bg-fg',
            !underline && 'opacity-0',
            canSlide && 'transition-[translate,width] duration-200 ease-out',
          )}
          style={underline ? { width: underline.width, translate: `${underline.left}px 0` } : undefined}
        />
      </div>
      {action ? <div className="flex w-full items-center gap-2 py-1.5 sm:w-auto">{action}</div> : null}
    </div>
  );
}

// Where the line under the open tab goes. It is measured again when the open tab, the tabs or the width change.
function useUnderline(list: RefObject<HTMLDivElement | null>, value: string, tabs: readonly Tab<string>[]) {
  const [underline, setUnderline] = useState<{ left: number; width: number } | null>(null);
  // The underline slides only after its first place is set, so it does not slide in when the page opens.
  const [canSlide, setCanSlide] = useState(false);
  useEffect(() => {
    if (!underline || canSlide) return;
    const frame = requestAnimationFrame(() => setCanSlide(true));
    return () => cancelAnimationFrame(frame);
  }, [underline, canSlide]);

  useLayoutEffect(() => {
    const row = list.current;
    if (!row) return;
    const measure = () => {
      const tab = row.querySelector<HTMLElement>('[aria-selected="true"]');
      setUnderline(tab ? { left: tab.offsetLeft, width: tab.offsetWidth } : null);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(row);
    return () => observer.disconnect();
  }, [list, value, tabs]);

  return { underline, canSlide };
}
