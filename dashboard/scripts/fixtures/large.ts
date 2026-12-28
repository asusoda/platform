// The same org with long lists, for perf.ts. The values come from the index, so each run measures the same lists.
import { fixtures } from './index.ts';
import { ORG } from './org.ts';
import { type At, clock, DAY, HOUR, MINUTE } from './time.ts';

const SOURCES = 2000;
const MEMBERS = 1500;
const KNOWLEDGE_RUNS = 200;
const ORDERS = 600;
const AUDIT_ENTRIES = 1000;

const DOMAINS = ['asu', 'club', 'competition', 'docs', 'events', 'upload'];
const WORDS = ['library', 'hours', 'dining', 'shuttle', 'robot', 'rules', 'faq', 'safety', 'workshop', 'sponsor', 'news'];
const FIRST_NAMES = ['Ana', 'Ben', 'Chloe', 'Dev', 'Eli', 'Farah', 'Gus', 'Hana', 'Ivan', 'Jade', 'Kofi', 'Lena', 'Milo'];
const LAST_NAMES = ['Ruiz', 'Okafor', 'Park', 'Shah', 'Novak', 'Haddad', 'Moreno', 'Sato', 'Petrov', 'Lin', 'Mensah'];
const ORDER_STATUSES = ['pending', 'processing', 'shipped', 'delivered', 'cancelled'];
const ACTIONS = ['PUT /api/organizations/<int:org_id>/modules', 'POST /api/points/<prefix>/import', 'job knowledge.crawl'];
const CRAWL_ERROR = 'The page answered 503 Service Unavailable';

type Product = { id: number; price: number };
type Member = ReturnType<typeof buildMember>;

export function largeFixtures(now: number = Date.now()) {
  const at = clock(now);
  const base = fixtures(now);
  const products = base[`/api/storefront/${ORG.prefix}/products`];
  const users = base[`/api/points/${ORG.prefix}/users`];
  const sources = buildList(SOURCES, (index) => buildSource(at, index));
  const members = buildList(MEMBERS, (index) => buildMember(at, index));
  const runs = buildList(KNOWLEDGE_RUNS, (index) => buildRun(at, index, sources[index * 7].key));
  const orders = buildList(ORDERS, (index) =>
    buildOrder(at, index, members[(index * 13) % members.length], products[index % products.length]),
  );
  const entries = buildList(AUDIT_ENTRIES, (index) => buildAuditEntry(at, index));
  return {
    ...base,
    [`/api/dashboard/${ORG.prefix}/knowledge/sources` as const]: { sources, can_publish: false },
    [`/api/dashboard/${ORG.prefix}/knowledge/runs` as const]: { runs },
    [`/api/points/${ORG.prefix}/users` as const]: { ...users, total_users: members.length, users: members },
    [`/api/storefront/${ORG.prefix}/orders` as const]: orders,
    [`/api/organizations/${ORG.id}/audit` as const]: { entries },
  };
}

function buildSource(at: At, index: number) {
  const domain = pick(DOMAINS, index);
  const isCrawled = index % 3 !== 0;
  const fetchedAt = at(-((index % 72) + 1) * HOUR);
  return {
    id: `00000000-0000-4000-9000-${String(index).padStart(12, '0')}`,
    key: `${domain}/${pick(WORDS, index)}-${pick(WORDS, index * 7 + 3)}-${index}`,
    url: isCrawled ? `https://${domain}.example.org/${pick(WORDS, index)}/${index}` : null,
    title: `${pick(WORDS, index)} ${pick(WORDS, index + 5)} ${index}`,
    category: domain === 'upload' ? 'documents' : domain,
    public: index % 17 === 0,
    version_id: null,
    content_hash: null,
    embedding_model: 'nomic-embed-text-v1.5',
    chunk_count: (index * 37) % 300,
    fetched_at: fetchedAt,
    updated_at: fetchedAt,
    crawl: isCrawled ? buildCrawl(index, fetchedAt) : null,
  };
}

const buildCrawl = (index: number, fetchedAt: string) => ({
  fetch_every_hours: pick([6, 24, 168], index),
  extractor: null,
  enabled: index % 11 !== 0,
  last_attempt_at: fetchedAt,
  last_error: index % 29 === 0 ? CRAWL_ERROR : null,
});

function buildMember(at: At, index: number) {
  const name = `${pick(FIRST_NAMES, index)} ${pick(LAST_NAMES, index * 5)} ${index}`;
  const username = name.toLowerCase().replaceAll(' ', '.');
  const joinedAt = at(-((index % 400) + 1) * DAY);
  return {
    id: 1000 + index,
    uuid: `5b1f0c2e-0000-4000-9000-${String(index).padStart(12, '0')}`,
    name,
    username,
    email: `${username}@example.edu`,
    major: null,
    discord_linked: index % 4 !== 0,
    points: (index * 53) % 900,
    joined_at: joinedAt,
    created_at: joinedAt,
  };
}

function buildRun(at: At, index: number, sourceKey: string) {
  const isFailed = index % 13 === 0;
  return {
    id: 10_000 - index,
    source_key: sourceKey,
    kind: index % 5 === 0 ? 'upload' : 'crawl',
    started_at: at(-(index + 1) * 20 * MINUTE),
    duration_ms: 400 + ((index * 97) % 5000),
    changed: index % 3 === 0,
    chunks: isFailed ? null : (index * 11) % 200,
    error: isFailed ? CRAWL_ERROR : null,
  };
}

function buildOrder(at: At, index: number, member: Member, product: Product) {
  const quantity = (index % 3) + 1;
  const placedAt = at(-(index + 1) * 3 * HOUR);
  return {
    id: 5000 - index,
    user_id: member.id,
    total_amount: product.price * quantity,
    status: pick(ORDER_STATUSES, index),
    message: null,
    created_at: placedAt,
    updated_at: placedAt,
    organization_id: ORG.id,
    user_name: member.name,
    user_email: member.email,
    items: [{ id: index, product_id: product.id, quantity, price_at_time: product.price }],
  };
}

// Every third entry is a job run, the others are changes by an officer.
function buildAuditEntry(at: At, index: number) {
  const isJob = index % 3 === 2;
  return {
    id: 90_000 - index,
    created_at: at(-(index + 1) * 30 * MINUTE),
    source: isJob ? 'job' : 'http',
    action: pick(ACTIONS, index),
    org: ORG.prefix,
    actor_kind: isJob ? 'job' : 'officer',
    actor_id: isJob ? null : '1290000000000000101',
    status: isJob ? null : 200,
    details: isJob ? { result: index % 20 === 2 ? 'failed' : 'ok' } : null,
  };
}

const buildList = <T>(length: number, build: (index: number) => T): T[] => Array.from({ length }, (_, index) => build(index));

// The value at index. After the last value it starts again from the first.
const pick = <T>(values: T[], index: number): T => values[index % values.length];
