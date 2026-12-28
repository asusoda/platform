// The grid of features. Each card links to the docs page of its feature.
import {
  ArrowUpRight,
  Bell,
  CalendarDays,
  Code,
  Cpu,
  FileSearch,
  Gamepad2,
  type LucideIcon,
  Newspaper,
  Plug,
  Rocket,
  ShoppingBag,
  Users,
} from 'lucide-react';
import Link from 'next/link';
import { Section } from './section';

interface FeatureInfo {
  icon: LucideIcon;
  name: string;
  text: string;
  href: string;
}

const FEATURES: FeatureInfo[] = [
  {
    icon: Users,
    name: 'Members and points',
    text: 'A member list, points from events and a leaderboard.',
    href: '/docs/modules/points',
  },
  {
    icon: ShoppingBag,
    name: 'Merch store',
    text: 'Members spend points. Officers manage products and orders.',
    href: '/docs/modules/store',
  },
  {
    icon: CalendarDays,
    name: 'Calendar sync',
    text: 'Notion events go to Google Calendar and a public feed.',
    href: '/docs/modules/calendar',
  },
  { icon: Bell, name: 'Alerts', text: 'Org events, such as a failed job or a site that is down, in your Discord channels.', href: '/docs/codebase/alerts' },
  { icon: Newspaper, name: 'Feeds', text: 'Job and hackathon posts in your Discord channels.', href: '/docs/modules/feeds' },
  {
    icon: Gamepad2,
    name: 'Discord bot',
    text: 'One bot for every org, with slash commands and games.',
    href: '/docs/modules/discord-bot',
  },
  {
    icon: Code,
    name: 'LeetCode',
    text: 'The daily question in Discord, with solve checks.',
    href: '/docs/modules/leetcode',
  },
  {
    icon: FileSearch,
    name: 'Knowledge search',
    text: 'Search over org documents and public pages.',
    href: '/docs/modules/knowledge',
  },
  { icon: Cpu, name: 'Godfather pods', text: 'GPU and CPU pods that members reach over SSH.', href: '/docs/modules/godfather' },
  {
    icon: Rocket,
    name: 'Hosting',
    text: 'Deploy org apps with health checks and rollback.',
    href: '/docs/modules/hosting',
  },
  {
    icon: Plug,
    name: 'MCP tools',
    text: 'The tools of each feature for agents, with scoped tokens.',
    href: '/docs/codebase/architecture#tools-and-the-mcp-server',
  },
];

export function Features() {
  return (
    <Section eyebrow="Features" title="Turn on what your org uses." text="Each org is a Discord server with its own features.">
      <div className="grid gap-px overflow-hidden rounded-xl border bg-fd-border grid-cols-2 lg:grid-cols-4">
        {FEATURES.map((feature) => (
          <FeatureCard key={feature.name} {...feature} />
        ))}
      </div>
    </Section>
  );
}

function FeatureCard({ icon: Icon, name, text, href }: FeatureInfo) {
  return (
    <Link
      href={href}
      className="group bg-fd-background p-4 sm:p-5 transition-colors duration-150 ease-out outline-none hover:bg-fd-accent/50 focus-visible:bg-fd-accent/50"
    >
      <div className="flex items-center justify-between">
        <Icon className="size-5" />
        <ArrowUpRight className="size-4 text-fd-muted-foreground opacity-0 transition-opacity duration-150 ease-out group-hover:opacity-100" />
      </div>
      <h3 className="mt-4 text-sm font-medium">{name}</h3>
      <p className="mt-1 text-sm text-fd-muted-foreground">{text}</p>
    </Link>
  );
}
