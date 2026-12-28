// The load test chart, with a link to all results.
import { ArrowRight } from 'lucide-react';
import Link from 'next/link';
import { ThemeImage } from '@/components/theme-image';
import { Section } from './section';

const CHART_TEXT = 'p95 latency vs. concurrent users, log scales: 35 ms at 50 users, 487 ms at 700, 9.6 s at 1,600';

export function Performance() {
  return (
    <Section eyebrow="Performance" title="Latency under load." text="Load test on synthetic data, median of 3 runs.">
      <figure className="mx-auto max-w-3xl">
        <div className="overflow-hidden rounded-xl border">
          <ThemeImage
            light="/benchmarks/scaling-light.svg"
            dark="/benchmarks/scaling-dark.svg"
            alt={CHART_TEXT}
            width={760}
            height={398}
            className="h-auto w-full"
          />
        </div>
      </figure>
      <Link href="/docs/project/performance" className="mt-8 inline-flex items-center gap-1 text-sm font-medium">
        All results
        <ArrowRight className="size-4" />
      </Link>
    </Section>
  );
}
