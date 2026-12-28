// The breadcrumb of the top bar: Org / Section / Page.
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { cx } from '../ui';

// One crumb of the top bar after the first, with a slash before it.
export function Crumb({ children, current, className }: { children: ReactNode; current?: boolean; className?: string }) {
  return (
    <li className={cx('flex min-w-0 items-center gap-1.5', className)}>
      <span aria-hidden className="text-muted/50">
        /
      </span>
      <span aria-current={current ? 'page' : undefined} className={cx('truncate', current ? 'font-medium text-fg' : 'text-muted')}>
        {children}
      </span>
    </li>
  );
}

// The first crumb: the mark and name of the space, as a link to its home page.
export function HomeCrumb({ to, mark, name }: { to: string; mark: ReactNode; name: string }) {
  return (
    <li className="flex min-w-0 items-center">
      <Link to={to} className="flex min-w-0 items-center gap-2 rounded-md px-1 py-0.5 text-muted transition-colors hover:text-fg">
        {mark}
        <span className="truncate">{name}</span>
      </Link>
    </li>
  );
}
