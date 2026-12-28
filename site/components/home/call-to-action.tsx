// The last block before the footer: start, or look at the code.
import Link from 'next/link';
import { repoUrl } from '@/lib/shared';
import { primaryButton, secondaryButton } from './buttons';

export function CallToAction() {
  return (
    <section className="border-b">
      <div className="mx-auto flex max-w-5xl flex-col items-start gap-6 px-6 py-16 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight md:text-3xl">Run it for your org.</h2>
          <p className="mt-2 text-fd-muted-foreground">Postgres or SQLite, with Docker or on one RunPod pod.</p>
        </div>
        <div className="flex gap-3">
          <Link href="/docs/quickstart" className={primaryButton}>
            Quickstart
          </Link>
          <a href={repoUrl} className={secondaryButton}>
            GitHub
          </a>
        </div>
      </div>
    </section>
  );
}
