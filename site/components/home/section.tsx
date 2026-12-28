// One block of the landing page: a small label, a title, a line of text and its content.
import type { ReactNode } from 'react';

interface SectionProps {
  eyebrow: string;
  title: string;
  text?: string;
  children: ReactNode;
}

export function Section({ eyebrow, title, text, children }: SectionProps) {
  return (
    <section className="border-b">
      <div className="mx-auto max-w-5xl px-6 py-20 md:py-24">
        <p className="font-mono text-xs tracking-wider text-fd-muted-foreground uppercase">{eyebrow}</p>
        <h2 className="mt-3 max-w-2xl text-2xl font-semibold tracking-tight text-balance md:text-4xl">{title}</h2>
        {text ? <p className="mt-3 max-w-2xl text-fd-muted-foreground text-pretty">{text}</p> : null}
        <div className="mt-10">{children}</div>
      </div>
    </section>
  );
}
