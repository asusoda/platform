// The links to the sections of a page. The section on the screen is marked.
import { useEffect, useState } from 'react';
import { cx } from '../../components/ui';

export type Section = { id: string; label: string };

export function SectionNav({ sections }: { sections: Section[] }) {
  const active = useActiveSection(sections.map((section) => section.id)) ?? sections[0]?.id;
  return (
    <nav aria-label="Settings sections" className="min-w-0 lg:sticky lg:top-10 lg:self-start">
      <ul className="-mx-4 flex gap-1 overflow-x-auto px-4 pb-1 sm:mx-0 sm:px-0 lg:flex-col lg:gap-0.5 lg:overflow-visible">
        {sections.map((section) => (
          <li key={section.id} className="shrink-0">
            <a
              href={`#${section.id}`}
              aria-current={active === section.id ? 'location' : undefined}
              className={cx(
                'flex h-8 items-center rounded-md px-2.5 text-sm whitespace-nowrap transition-colors',
                active === section.id ? 'bg-panel-2 font-medium text-fg' : 'text-muted hover:bg-panel-2/60 hover:text-fg',
              )}
            >
              {section.label}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}

// The id of the section nearest the top of the viewport.
function useActiveSection(ids: string[]): string | undefined {
  const [active, setActive] = useState<string>();
  // ids is a new list on every render. as one text it stays the same, so the effect does not run each time.
  const key = ids.join(',');
  useEffect(() => {
    const seen = new Map<string, boolean>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) seen.set(entry.target.id, entry.isIntersecting);
        const first = key.split(',').find((id) => seen.get(id));
        if (first) setActive(first);
      },
      { rootMargin: '-80px 0px -55% 0px' },
    );
    for (const id of key.split(',')) {
      const node = document.getElementById(id);
      if (node) observer.observe(node);
    }
    return () => observer.disconnect();
  }, [key]);
  return active;
}
