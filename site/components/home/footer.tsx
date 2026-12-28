// The footer of the landing page.
import Link from 'next/link';
import { BuiltBy, OrgMarks } from '@/components/org-marks';
import { repoUrl } from '@/lib/shared';

export function Footer() {
  const linkClass = 'transition-colors duration-150 ease-out hover:text-fd-foreground';
  return (
    <footer className="mx-auto flex w-full max-w-5xl flex-col gap-4 px-6 py-10 text-xs text-fd-muted-foreground sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-center gap-3">
        <OrgMarks size="sm" />
        <BuiltBy />
      </div>
      <nav aria-label="Footer" className="flex gap-4">
        <Link href="/docs" className={linkClass}>
          Docs
        </Link>
        <a href={repoUrl} className={linkClass}>
          GitHub
        </a>
        <a href={`${repoUrl}/blob/main/LICENSE`} className={linkClass}>
          License
        </a>
      </nav>
    </footer>
  );
}
