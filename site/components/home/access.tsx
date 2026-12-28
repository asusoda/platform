// What keeps the data of one org away from the others.
import { Lock, ScrollText, ShieldCheck, Timer } from 'lucide-react';
import { Section } from './section';

const ACCESS_RULES = [
  { icon: ShieldCheck, name: 'Access checks', text: 'Member and officer checks on every org route.' },
  { icon: ScrollText, name: 'Audit log', text: 'Each change by an officer or a token is recorded.' },
  { icon: Lock, name: 'Encrypted secrets', text: 'Org secrets and OAuth grants are encrypted at rest.' },
  { icon: Timer, name: 'Short-lived access', text: 'SSH certificates last 12 hours. Tokens are revocable.' },
];

export function Access() {
  return (
    <Section eyebrow="Access" title="Member data stays in its org.">
      <div className="grid grid-cols-2 gap-x-6 gap-y-8 md:gap-x-10 lg:grid-cols-4">
        {ACCESS_RULES.map(({ icon: Icon, name, text }) => (
          <div key={name}>
            <Icon className="size-5 text-fd-muted-foreground" />
            <h3 className="mt-4 text-sm font-medium">{name}</h3>
            <p className="mt-1 text-sm text-fd-muted-foreground">{text}</p>
          </div>
        ))}
      </div>
    </Section>
  );
}
