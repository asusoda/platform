// The path and the mark of the superadmin space.
import { ShieldCheck } from 'lucide-react';
import { cx } from '../ui';

// The path of the superadmin space. The org switcher offers it to the superadmin.
export const ADMIN_PATH = '/admin';

// The mark of the superadmin space, in the size of an org mark.
export function AdminMark({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cx('flex shrink-0 items-center justify-center rounded-md bg-fg text-bg', className ?? 'size-6')}>
      <ShieldCheck className="size-[60%]" />
    </span>
  );
}
