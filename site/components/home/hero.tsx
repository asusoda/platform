// The top of the landing page: what Platform is, who builds it and the demo video.
import { ArrowRight } from 'lucide-react';
import Link from 'next/link';
import { Contributors } from '@/components/contributors';
import { DemoVideo } from '@/components/demo-video';
import { BuiltBy, OrgMarks } from '@/components/org-marks';
import { repoUrl } from '@/lib/shared';
import { primaryButton, secondaryButton } from './buttons';

export function Hero() {
  return (
    <section className="relative overflow-hidden border-b">
      <div className="grid-bg pointer-events-none absolute inset-0" />
      <div className="relative mx-auto flex max-w-5xl flex-col items-center px-6 pt-20 pb-16 text-center md:pt-28">
        <a
          href={repoUrl}
          className="mb-8 inline-flex items-center gap-2 rounded-full border bg-fd-background px-3 py-1 text-xs text-fd-muted-foreground transition-colors duration-150 ease-out hover:text-fd-foreground"
        >
          Open source
          <span className="h-3 w-px bg-fd-border" />
          Self-hosted
        </a>
        <h1 className="max-w-3xl text-4xl font-semibold tracking-tight text-balance md:text-6xl">
          Infrastructure for student organizations
        </h1>
        <p className="mt-5 max-w-xl text-base text-pretty text-fd-muted-foreground md:text-lg">
          One deployment for many orgs, each with the features it needs.
        </p>
        <div className="mt-8 flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
          <Link href="/docs" className={primaryButton}>
            Read the docs
            <ArrowRight className="size-4" />
          </Link>
          <a href={repoUrl} className={secondaryButton}>
            View on GitHub
          </a>
        </div>
        <div className="mt-10 flex items-center gap-3 text-sm text-fd-muted-foreground">
          <OrgMarks />
          <BuiltBy />
        </div>
        <Contributors className="mt-6 flex flex-col items-center" />
        <DemoVideo className="mt-14 w-full" />
      </div>
    </section>
  );
}
