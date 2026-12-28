// The classes that the rows of the sidebar share.
import { cx } from '../ui';

// The sidebar content is always 248px wide. The rail shows its first 56px: each row starts with a 40px icon box.
export const itemClass =
  'flex h-8 shrink-0 items-center gap-2.5 overflow-hidden rounded-md px-3 text-sm whitespace-nowrap transition-colors duration-150';
export const quietItem = 'text-muted hover:bg-panel-2/70 hover:text-fg';
export const labelClass = (collapsed: boolean) => cx('truncate transition-opacity duration-150', collapsed && 'opacity-0');
