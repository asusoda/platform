// The Settings page: the sections of the org's settings, and the links to them.
import { type ReactNode, useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { PageHeader, PageSkeleton } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { BrandingSection } from './branding';
import { GeneralSection } from './general';
import { LimitsSection } from './limits';
import { SecretsSection } from './secrets';
import { type Section, SectionNav } from './section-nav';

// Sections that moved to their own pages, for links made before the move.
const MOVED: Record<string, string> = {
  '#calendar': 'calendar',
  '#leetcode': 'leetcode',
  '#modules': 'explore',
  '#modules-link': 'explore',
};

export function SettingsPage() {
  const { org, prefix } = useCurrentOrg();
  useHashSection(prefix, Boolean(org));
  if (!org) return <PageSkeleton />;
  const sections: (Section & { body: ReactNode })[] = [
    { id: 'general', label: 'General', body: <GeneralSection orgId={org.id} /> },
    { id: 'branding', label: 'Branding', body: <BrandingSection name={org.name} prefix={prefix} /> },
    { id: 'secrets', label: 'Secrets', body: <SecretsSection orgId={org.id} prefix={prefix} /> },
    { id: 'limits', label: 'Limits', body: <LimitsSection orgId={org.id} /> },
  ];
  return (
    <>
      <PageHeader />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[160px_minmax(0,1fr)] lg:gap-10">
        <SectionNav sections={sections} />
        <div className="min-w-0 space-y-6">
          {sections.map((section) => (
            <section key={section.id} id={section.id} className="scroll-mt-20 md:scroll-mt-8">
              {section.body}
            </section>
          ))}
        </div>
      </div>
    </>
  );
}

// Scrolls to the section in the URL hash once the page shows, or opens the page a section moved to.
function useHashSection(prefix: string, isReady: boolean) {
  const { hash } = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    if (MOVED[hash]) {
      navigate(`/${prefix}/${MOVED[hash]}`, { replace: true });
      return;
    }
    if (isReady && hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash, prefix, isReady, navigate]);
}
