// The orgs that build Platform: their logos, and the line that names them.
import Image from 'next/image';
import { Fragment } from 'react';
import { cn } from '@/lib/cn';
import { ORGS } from '@/lib/orgs';

const SIZES_PX = { sm: 22, md: 32 } as const;

// The org logos as overlapping circles, each a link with a tooltip.
export function OrgMarks({ size = 'md', className }: { size?: keyof typeof SIZES_PX; className?: string }) {
  const sizePx = SIZES_PX[size];
  return (
    <ul aria-label="Orgs that build Platform" className={cn('flex items-center', className)}>
      {ORGS.map((org, index) => (
        <li key={org.url} className="relative hover:z-10 focus-within:z-10" style={{ marginLeft: index ? -sizePx / 3 : 0 }}>
          <a
            href={org.url}
            aria-label={org.name}
            className="group relative block rounded-full ring-2 ring-fd-background transition-transform duration-150 ease-out outline-none hover:-translate-y-0.5 focus-visible:-translate-y-0.5 focus-visible:ring-fd-ring"
          >
            <span
              className="grid place-items-center overflow-hidden rounded-full border border-black/10 dark:border-white/15"
              style={{ width: sizePx, height: sizePx, background: org.background }}
            >
              <Image src={org.logo} alt="" width={sizePx} height={sizePx} className="size-[72%]" />
            </span>
            <span
              aria-hidden="true"
              className="pointer-events-none absolute bottom-full left-1/2 mb-2 -translate-x-1/2 translate-y-1 rounded-md border bg-fd-popover px-2 py-1 text-xs whitespace-nowrap text-fd-popover-foreground opacity-0 shadow-md transition duration-150 ease-out group-hover:translate-y-0 group-hover:opacity-100 group-focus-visible:translate-y-0 group-focus-visible:opacity-100"
            >
              {org.name}
            </span>
          </a>
        </li>
      ))}
    </ul>
  );
}

// "Built by A and B at ASU", with a link for each org.
export function BuiltBy({ className }: { className?: string }) {
  return (
    <p className={className}>
      Built by{' '}
      {ORGS.map((org, index) => (
        <Fragment key={org.url}>
          {separatorBefore(index, ORGS.length)}
          <a
            href={org.url}
            className="font-medium text-fd-foreground underline decoration-fd-border underline-offset-4 transition-colors duration-150 ease-out hover:decoration-fd-foreground"
          >
            {org.short}
          </a>
        </Fragment>
      ))}{' '}
      at ASU
    </p>
  );
}

// "A, B and C"
function separatorBefore(index: number, count: number) {
  if (index === 0) return null;
  return index === count - 1 ? ' and ' : ', ';
}
