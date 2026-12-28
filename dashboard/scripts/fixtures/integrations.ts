// The services the org connects, with the fields of each, and the ASU sign-in.
import { unlocks } from './modules.ts';
import { ORG } from './org.ts';
import { type At, DAY } from './time.ts';

interface Field {
  name: string;
  label: string;
  hint: string;
  kind: string;
  secret: boolean;
  optional: boolean;
  set: boolean;
  value: string | null;
  updated_at: string | null;
}

interface Integration {
  key: string;
  title: string;
  description: string;
  docs: string;
  fields: Field[];
  editable: boolean;
  source: string | null;
  testable: boolean;
  used_by: string[];
  metered_by?: string[];
}

const ASU_SIGNED_OUT = {
  title: 'ASU',
  signed_in: false,
  signed_in_by: null,
  signed_in_at: null,
  expired_at: null,
  blocked: null,
  attempt: null,
};

export function integrationRoutes(at: At) {
  const integrations = buildIntegrations(at);
  return {
    [`/api/dashboard/${ORG.prefix}/integrations` as const]: {
      integrations: integrations.map((integration) => ({ ...integration, metered_by: integration.metered_by ?? [], unlocks: unlocks(integration.key) })),
      oauth: {
        notion: { title: 'Notion', connected: true, connected_by: 'ash', connected_at: at(-2 * DAY), blocked: null },
        google: { title: 'Google', connected: false, connected_by: null, connected_at: null, blocked: null },
      },
      secrets_key: true,
    },
    [`/api/dashboard/${ORG.prefix}/submodules/asu/signin` as const]: ASU_SIGNED_OUT,
  };
}

function buildIntegrations(at: At): Integration[] {
  const field = (
    name: string,
    label: string,
    hint: string,
    setOffset: number | null = null,
    kind = 'text',
    more: Partial<Field> = {},
  ): Field => ({
    name,
    label,
    hint,
    kind,
    secret: true,
    optional: false,
    set: setOffset !== null,
    value: null,
    updated_at: setOffset === null ? null : at(setOffset),
    ...more,
  });

  return [
    {
      key: 'discord',
      title: 'Discord',
      description: "Connect the org's Discord server. One Discord app serves every org; the deployment sets it in .env.",
      docs: 'modules/discord-bot',
      fields: [],
      editable: false,
      source: 'deployment',
      testable: true,
      used_by: ['auth', 'bot.leetcode'],
    },
    {
      key: 'embeddings',
      title: 'Embeddings',
      description: 'Connect an OpenAI-compatible embeddings service for meaning search.',
      docs: 'modules/knowledge',
      fields: [
        field('embeddings_url', 'Base URL', 'For example https://openrouter.ai/api/v1, on a public address. Platform adds /embeddings.', -4 * DAY, 'url', {
          secret: false,
          value: 'https://embed.example.org/v1',
        }),
        field('embeddings_model', 'Model', 'A model that returns 1024 numbers, such as Qwen3-Embedding-0.6B, or baai/bge-m3 on OpenRouter.', -4 * DAY, 'text', {
          secret: false,
          value: 'Qwen3-Embedding-0.6B',
        }),
        field('embeddings_api_key', 'API key', 'Leave empty when the service needs no key. For OpenRouter, empty uses the OpenRouter key.', -4 * DAY, 'text', { optional: true }),
        field('embeddings_query_prefix', 'Query prefix', 'Text put before each search query. Qwen3-Embedding takes an instruction here.', null, 'text', {
          secret: false,
          optional: true,
        }),
      ],
      editable: true,
      source: 'org',
      testable: true,
      used_by: ['knowledge'],
    },
    {
      key: 'firecrawl',
      title: 'Firecrawl',
      description: 'Connect a Firecrawl server to read pages that need JavaScript.',
      docs: 'modules/knowledge',
      fields: [
        field('firecrawl_url', 'Server URL', 'For example https://api.firecrawl.dev. It must be on a public address.', null, 'url', { secret: false }),
        field('firecrawl_api_key', 'API key', 'Leave empty for a server that needs no key.', null, 'text', { optional: true }),
      ],
      editable: true,
      source: null,
      testable: true,
      used_by: ['knowledge'],
    },
    {
      key: 'github',
      title: 'GitHub',
      description: "Connect the org's GitHub repos with a read-only token.",
      docs: 'modules/hosting',
      fields: [field('github_token', 'Access token', 'A fine-grained token with read access to Actions and Contents.', -9 * DAY)],
      editable: true,
      source: 'org',
      testable: true,
      used_by: ['dashboard', 'hosting'],
    },
    {
      key: 'google',
      title: 'Google',
      description: 'Connect a Google Cloud service account for the org.',
      docs: 'modules/calendar',
      fields: [field('google_service_account', 'Service account key', 'The JSON key of a service account with the Calendar API on.', -30 * DAY, 'json')],
      editable: true,
      source: 'org',
      testable: true,
      used_by: ['calendar'],
    },
    {
      key: 'notion',
      title: 'Notion',
      description: "Connect the org's Notion workspace.",
      docs: 'modules/calendar',
      fields: [field('notion_api_key', 'Integration token', 'Notion > Settings > Integrations.')],
      editable: true,
      source: null,
      testable: true,
      used_by: ['calendar'],
    },
    {
      key: 'openrouter',
      title: 'OpenRouter',
      description: 'Connect an OpenRouter account for hosted models.',
      docs: 'integrations',
      fields: [field('openrouter_api_key', 'API key', 'OpenRouter > Settings > API Keys. Embeddings uses this key when its base URL is OpenRouter.', null)],
      editable: true,
      source: null,
      testable: true,
      used_by: ['knowledge'],
    },
    {
      key: 'runpod',
      title: 'RunPod',
      description: "Connect the org's RunPod account.",
      docs: 'modules/godfather',
      fields: [field('runpod_api_key', 'API key', 'RunPod > Settings > API Keys, with read and write access.', -12 * DAY)],
      editable: true,
      source: 'org',
      testable: true,
      used_by: ['godfather', 'hosting'],
    },
    {
      key: 'searxng',
      title: 'Web search (SearXNG)',
      description: 'Connect a SearXNG server for live web search.',
      docs: 'modules/knowledge',
      fields: [
        field('searxng_url', 'Server URL', 'A SearXNG server with the json format on, on a public address.', null, 'url', { secret: false }),
        field('searxng_engines', 'Engines', 'Comma-separated. Leave empty for google,brave,bing.', null, 'text', { secret: false, optional: true }),
      ],
      editable: true,
      source: 'deployment',
      testable: true,
      used_by: ['knowledge'],
    },
  ];
}
