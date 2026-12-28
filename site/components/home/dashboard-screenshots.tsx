// Three pages of the dashboard. npm run screenshots in dashboard/ takes these pictures again.
import { ThemeImage } from '@/components/theme-image';
import { Section } from './section';

const SCREENSHOTS = [
  { name: 'explore', title: 'Features', alt: 'Explore page with the features an org can add' },
  { name: 'tokens', title: 'Scoped tokens', alt: 'Tokens page with a new agent token and its scopes' },
  { name: 'godfather', title: 'Godfather pods', alt: 'Godfather page with the org pods and their sessions' },
];

export function DashboardScreenshots() {
  return (
    <Section eyebrow="Dashboard" title="One dashboard for each org." text="Officers manage features, tokens and pods.">
      <div className="grid gap-6 md:grid-cols-3">
        {SCREENSHOTS.map(({ name, title, alt }) => (
          <figure key={name}>
            <div className="rounded-xl border bg-fd-card p-1.5 shadow-sm">
              <div className="overflow-hidden rounded-lg border">
                <ThemeImage
                  light={`/screenshots/${name}-light.webp`}
                  dark={`/screenshots/${name}-dark.webp`}
                  alt={alt}
                  width={2880}
                  height={1800}
                  sizes="(min-width: 768px) 320px, 100vw"
                  className="h-auto w-full"
                />
              </div>
            </div>
            <figcaption className="mt-3 text-sm font-medium">{title}</figcaption>
          </figure>
        ))}
      </div>
    </Section>
  );
}
