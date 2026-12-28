// The home page of the org: a summary of every module.
import { buildTokens } from './access.ts';
import { buildActivity, type Notice } from './activity.ts';
import { buildFeeds } from './feeds.ts';
import { buildPodSummary } from './godfather.ts';
import { buildSources } from './knowledge.ts';
import { MODULES } from './modules.ts';
import { BRANDING, ORG } from './org.ts';
import { type At, DAY, HOUR, MINUTE } from './time.ts';

export function overviewRoutes(at: At) {
  return {
    [`/api/dashboard/${ORG.prefix}/overview` as const]: buildOverview(at),
  };
}

function buildOverview(at: At) {
  const sources = buildSources(at);
  return {
    organization: { id: ORG.id, name: ORG.name, prefix: ORG.prefix, branding: BRANDING },
    modules: MODULES,
    sections: {
      members: { total: 214 },
      points: { total: 18420, last_30_days: 2310 },
      storefront: { products: 12, pending_orders: 3 },
      godfather: buildPodSummary(at),
      feeds: {
        feeds: buildFeeds(at).map((feed, index) => ({
          key: feed.key,
          kind: feed.kind,
          module: 'feeds',
          enabled: feed.enabled,
          every_hours: feed.every_hours,
          last_run_at: feed.last_run_at,
          last_error: feed.last_error,
          posted_7_days: [14, 3, 0][index],
        })),
      },
      apps: {
        apps: [
          { name: 'rover-telemetry', provider: 'runpod', repo: 'robotics-club/rover-telemetry', tag: 'v1.8.2', status: 'healthy', deployed_at: at(-2 * HOUR), error: null },
          { name: 'parts-inventory', provider: 'runpod', repo: 'robotics-club/parts-inventory', tag: 'v0.4.0', status: 'healthy', deployed_at: at(-6 * DAY), error: null },
          { name: 'match-scout', provider: 'runpod', repo: 'robotics-club/match-scout', tag: 'v2.0.0-rc1', status: 'deploying', deployed_at: at(-3 * MINUTE), error: null },
        ],
      },
      knowledge: {
        sources: sources.length,
        crawled: sources.filter((source) => source.crawl).length,
        failing: sources.filter((source) => source.crawl?.last_error).map((source) => ({ key: source.key, url: source.url, error: source.crawl!.last_error })),
      },
      tokens: {
        tokens: buildTokens(at).map(({ name, kind, scopes, last_used_at }) => ({ name, kind, scopes, last_used_at })),
        cli_tokens: 58,
      },
    },
    problems: [] as Notice[],
    ...buildActivity(at),
    generated_at: at(-20 * 1000),
  };
}
