// The avatar of each contributor as overlapping circles, each a link to their GitHub profile.
import Image from 'next/image';
import { repoUrl } from '@/lib/shared';

// The fields of GET /repos/<repo>/contributors that we read.
interface Contributor {
  login: string;
  avatar_url: string;
  html_url: string;
  type: string;
}

const CONTRIBUTORS_URL = `${repoUrl.replace('https://github.com/', 'https://api.github.com/repos/')}/contributors?per_page=100`;
const ONE_DAY_SECONDS = 86400;
// Accounts of agents that GitHub lists as users
const AGENT_LOGINS = new Set(['claude']);
const AVATAR_PX = 28;

export async function Contributors({ className }: { className?: string }) {
  const people = await fetchContributors();
  if (!people.length) return null;
  return (
    <div className={className}>
      <ul aria-label="Contributors" className="flex flex-wrap items-center">
        {people.map((person, index) => (
          <li key={person.login} className="relative hover:z-10 focus-within:z-10" style={{ marginLeft: index ? -AVATAR_PX / 3 : 0 }}>
            <a
              href={person.html_url}
              aria-label={person.login}
              title={person.login}
              className="block rounded-full ring-2 ring-fd-background transition-transform duration-150 ease-out outline-none hover:-translate-y-0.5 focus-visible:-translate-y-0.5 focus-visible:ring-fd-ring"
            >
              <Image
                src={`${person.avatar_url}&s=${AVATAR_PX * 2}`}
                alt=""
                width={AVATAR_PX}
                height={AVATAR_PX}
                className="rounded-full border border-black/10 dark:border-white/15"
              />
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

// The people who committed to the repo, refreshed once a day. Empty when GitHub does not answer, so the page only
// loses this row.
async function fetchContributors(): Promise<Contributor[]> {
  try {
    const response = await fetch(CONTRIBUTORS_URL, { next: { revalidate: ONE_DAY_SECONDS } });
    if (!response.ok) return [];
    const contributors = (await response.json()) as Contributor[];
    return contributors.filter(({ type, login }) => type === 'User' && !AGENT_LOGINS.has(login.toLowerCase()));
  } catch {
    return [];
  }
}
