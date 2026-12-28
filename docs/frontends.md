# Frontends

Platform has one frontend, `dashboard/`. Officers use it to see and control what each org runs. Members use its store pages, `/store/<org>`, and the Godfather member page, `/godfather/<org>`. SoDA serves it at admin.thesoda.io.

```mermaid
flowchart LR
  officer["dashboard/ officer pages"] -->|"platform token"| dash["/api/dashboard/#lt;org#gt;/..."]
  officer -->|"platform token"| mods["/api/points, /api/storefront, /api/calendar and other module routes"]
  store["dashboard/ member store, /store/#lt;org#gt;"] --> login["GET /api/auth/store_login (Discord sign-in)"]
  store -->|"session cookie"| orders["/api/storefront/#lt;org#gt;/members/..."]
  officer --> auth["/api/auth/login, /api/auth/exchange"]
```

## Officer dashboard

`dashboard/` is a Vite and React app with Tailwind and TanStack Query. It calls the API and has no server code.

Sidebar sections follow the Explore categories: Members (Points, Store), AI (Knowledge), Automations (Job alerts, Hackathons, Calendar, Uptime), Discord (LeetCode), Compute (Godfather), Apps (Hosting). Alerts, Tokens, Activity and Settings sit at the bottom. Labels are short: Job alerts, not Job alert feeds.

- A module that is off hides its page. Opening it anyway links to Explore.
- Old paths redirect:

| Old | New |
| --- | --- |
| `ci`, `notifications` | Activity tabs |
| `modules`, `agents` | Explore |
| `integrations` | Explore, Integrations |
| `apps` | Hosting |
| `compute`, `hosting?tab=pods` | Godfather |
| `mcp` | Tokens |
| `webhooks` | Alerts |

The sidebar collapses to a 56px icon rail with Ctrl+B, Cmd+B or `[`. State is in `localStorage` (`platform.sidebar`). On a phone it is a menu.

The top bar shows Org / Section / Page. Each page starts with `PageHeader`: title, one short line, a Docs link, actions. These come from the registry. No long explanations in the UI, link to `docs/` instead.

Shared parts in `dashboard/src/components/ui/`:

| Part | Use |
| --- | --- |
| `CardHeader` | title and count |
| `TabBar` | tabs, search or filters on the right |
| `TextButton`, `LinkButton` | row title or small action, link styled as a button |
| `Segmented` | range or preset |
| `EmptyState`, `PageError` | one short line, Try again |
| `BannerLink` | a line that links to a fix |
| `Dialog` | every add or edit form |
| `useSelection`, `SelectionBar` | multi-select with a bottom action bar |

Delete, stop, restart and discard always confirm first.

Lists that can be long (knowledge sources, points members and events, knowledge runs, store orders) show 100 rows, or 50 runs, and a button that shows more. A search field filters with `useDeferredValue`, so typing does not wait for the list. The audit log rows use `content-visibility: auto`.

One React Query client (`dashboard/src/lib/query-client.ts`):

- Fresh 30 seconds, kept 10 minutes. No refetch on focus. Live pages poll with `refetchInterval`.
- Memory only (answers hold member details). Sign out clears it.
- `prefetch` in `registry.tsx` runs on sidebar hover and on page open.
- Requests that fail on an expired token share one refresh.

| Page | Shows |
| --- | --- |
| Overview | A link to the open notifications in Activity, the main counts, CI, and the services, feeds and sessions of the modules that are on, recent changes and job runs |
| Explore | Three tabs, one search. Features: modules by category with Add or Remove (Remove keeps data) and sub-module switches. Shared (`?tab=shared`): shared apps and shared content to subscribe to. Integrations (`?tab=integrations`): connected services with Test. See [integrations.md](./integrations.md) |
| Explore module (`explore/<module>`) | One module: switch, needs, sub-modules, limits use, tool group, newest notifications |
| Points | Members by points. Member drawer (`?member=`) with history, Edit, Award. Award by email, username or Discord ID. Check-in CSV upload. Events with delete. Polls every 15 seconds |
| Store | Products (add, edit, delete) and orders (status, message, delete). Cancel or delete refunds points |
| Calendar | Notion and Google settings, sync schedule, sync now, last error, upcoming events |
| LeetCode | The daily post settings: channel, role to ping and time, and the last daily posts with a link to each message (from `deliveries`). The slash commands are in [leetcode](modules/leetcode.md) |
| Godfather | Member pods with live status: create, start, stop, restart, terminate, access, sessions, files, settings |
| Alerts | Destinations (Discord webhooks, test, last result) and routes per event. See [alerts.md](./alerts.md) |
| Job alerts, Hackathons | Feeds of one kind: create, pause, run now, delete, last 50 runs and items. `?new=<submodule>/<feed>` opens the form. See [feeds](modules/feeds.md) |
| Hosting | Apps by kind on RunPod or This server. Register, templates from `apps/`, deploy with dry run, roll back, restart, logs, delete |
| Knowledge | Sources by domain: upload, crawl, pause, delete, search settings, test search |
| Uptime | Monitors: state, 24h and 7d uptime, last 30 checks. Add, edit, pause, check now |
| Tokens | Machine tokens (create, revoke) and the MCP card: server URL, `Authorization: Bearer plat_...`, OAuth status |
| Activity | Tabs: Timeline (everything, newest first, with filters), Notifications, Errors (with stack traces), Changes (audit log), Knowledge runs, CI runs. Bulk resolve, reopen or delete. The top bar bell shows the open count |
| Settings | General, branding, org secrets, and the org's limits with what it uses |

The dashboard uses these officer routes in `modules/dashboard/`:

| Route | Does |
| --- | --- |
| `GET /api/dashboard/<org>/overview` | Every section in one response |
| `GET /api/dashboard/<org>/modules` | `categories`, and for each module that is not Core: `name`, `title`, `description`, `category`, `switchable`, `enabled`, `ready`, `needs` (each with `key`, `label`, `kind`, `optional` and `connected`) and `submodules`. Explore sets a switch with `PUT /api/organizations/<id>/modules` |
| `GET /api/dashboard/<org>/trends?days=30` | One series per chart, a value per UTC day (7 to 90 days). Modules that are off have no series |
| `GET /api/dashboard/<org>/ci` | The latest runs for each listed repo, kept in a cache for 120 seconds |
| `PUT /api/dashboard/<org>/ci/repos` | Sets the repo list: `{"repos": ["owner/name"]}`, 20 or fewer |
| `GET`, `PUT /api/dashboard/<org>/tool-groups` | Gets or sets the tool groups the org's tokens can reach: `{"groups": [...]}`, or `null` for every group. `GET` gives `allowed` and `groups` (`key`, `layer`, `tools`) |
| `GET`, `PUT /api/dashboard/<org>/branding` | Gets or sets `logo_url` (https), `accent_color` (`#RRGGBB`) and `website_url` (https). An empty string or null removes a value |
| `/api/dashboard/<org>/alerts/...` | List, add, change, delete and test alert destinations, and read the messages sent. See [alerts.md](./alerts.md) |
| `/api/dashboard/<org>/hosting/providers` | The hosting providers: `name`, `title`, `integration` and `configured` for the org. The Provider selects disable a provider that is not configured and link to Integrations |
| `/api/dashboard/<org>/apps/...` | List, register, delete, deploy and roll back apps, and read the pod. The same operations as `/api/apps` in [Hosting](modules/hosting.md), for officers |
| `/api/dashboard/<org>/knowledge/...` | List and delete sources, upload documents, add and run crawls, read and set the search settings, start a reindex, read the run log, and search. The same operations as `/api/knowledge` in [knowledge](modules/knowledge.md), for officers. The sources list also says if the org may publish public sources |

The other pages use the routes of their modules: `/api/points`, `/api/storefront`, `/api/calendar`, `/api/compute`, `/api/feeds`, `/api/uptime`, `/api/organizations` and `/api/superadmin`.

For private repos, connect GitHub on the Integrations tab of Explore with a read-only token that can read Actions.

Settings has General, Branding, Secrets and Limits ([Limits](./limits.md)). Old `settings#calendar`, `#leetcode` and `#modules` links redirect.

- Org branding (Settings): logo, website, accent color. `--accent` colors only primary buttons and the org initial.
- Type and colors match `site/`: Geist, Geist Mono, fumadocs-ui grays (`dashboard/src/index.css`).
- Light and dark follow the system. Transitions are 150 to 200 ms, off with reduced motion.

- Sign-in pages use `AuthFrame`. Docs links go to `VITE_SITE_URL` (default https://platform.ais-asu.com).
- A resolved problem reopens when its message changes. Resolved ids live in `dashboard.resolved`. Events keep 30 days, newest 200.

`OrgMarks` (`src/components/built-by.tsx`) shows the builder orgs' logos on sign-in pages and the `site/` landing. The landing also shows contributor avatars (`site/components/contributors.tsx`). To add an org:

1. Put a square SVG logo with a transparent background in `dashboard/public/orgs/` and in `site/public/orgs/`.
2. Add one entry to `BUILT_BY` in `dashboard/src/lib/links.ts` and to `orgs` in `site/lib/orgs.ts`: the name, the short name, the website, the logo path and the fill of the disk. The fill is fixed, so the logo looks the same on light and dark pages.

To check that long lists stay fast, run `npm run perf` in `dashboard/`. It answers the API from `largeFixtures()` in `scripts/fixtures/large.ts` (2,000 knowledge sources, 1,500 members, 600 orders, 1,000 audit log entries) and prints the time of each step and its long tasks.

After a UI change, refresh the landing assets from `dashboard/`. Both use the fictional org in `scripts/fixtures/` and need Playwright Chromium (or `PLAYWRIGHT_CHROMIUM`).

| Command | Writes | Notes |
| --- | --- | --- |
| `npm run screenshots` | `site/public/screenshots/` | |
| `npm run demo-video` | `site/public/demo/` (mp4, webm, poster) | needs ffmpeg with x264, vp9, webp. About 15 minutes. Story in `scripts/demo-video/story.ts` |

Officers sign in at `/api/auth/login?client=dashboard`. After Discord, the API sends them to `DASHBOARD_URL/auth/` with a one-time code.

```bash
cd dashboard
cp .env.example .env     # VITE_API_URL=http://localhost:8000
npm install
npm run dev              # http://localhost:5173
npm test
npm run coverage         # tests with the coverage floors, as in CI
npm run build            # dist/
```

To deploy the dashboard:

1. Host `dashboard/` as a static site. On Vercel, set the root folder to `dashboard`, the build to `npm run build` and the output to `dist`. Send every path to `index.html`.
2. Set `VITE_API_URL` to the API URL.
3. Set `DASHBOARD_URL` on the API to the dashboard URL. The API adds it to CORS and uses it for the sign-in return.

One `dashboard` image runs on every server. `VITE_API_URL` and `VITE_SITE_URL` are read at container start:

```mermaid
flowchart LR
  E[".env"] --> S["deploy/frontend-config.mjs"] --> C["dist/config.js<br/>no-store"] --> R["runtime-config.ts"]
```

- Missing keys fall back to build values (`npm run dev` uses those).
- Empty `VITE_API_URL` stops the container. Recreate the container after changing `.env`.

### Code layout

`dashboard/src/pages/registry.tsx` lists every org page (path, label, description, docs, icon, section, module, component). `src/app.tsx` builds routes and `src/components/shell/org-shell.tsx` builds the sidebar from it. A small page is one file. A large page is a folder with `index.tsx` and a `shared.tsx`.

These files hold the parts that two or more pages use. Use them on a new page. Do not style a one-off control.

| File | Holds |
| --- | --- |
| `src/components/ui/` (import from `components/ui`) | `PageHeader`, `BackLink`, `DocsLink`, `Card`, `CardHeader`, `Row`, `Stat`, `StatGrid`, `Table`, `Th`, `Td`, `Tr`, `Button` (sizes `md`, `sm`, `icon`), `IconButton`, `TextButton`, `LinkButton`, `Segmented`, `DeleteButton`, `Input`, `SearchInput`, `Select`, `Textarea`, `Field`, `Switch`, `CheckOption`, `Badge`, `Dot`, `Mono`, `Code`, `EmptyState`, the loading skeletons, `ErrorNote`, `PageError`, `OkNote`, `Notice`, `BannerLink`, `Dialog`, `Drawer`, `FormActions`, and `useShowMore` with `ShowMore` for long lists |
| `src/components/tabs.tsx` | `TabBar` and `useTabParam`: tabs that keep the open tab in `?tab=` |
| `src/components/tooltip.tsx` | `Tooltip`: a label on hover and keyboard focus, with optional keys. `Kbd` |
| `src/components/module-gate.tsx` | `ModuleGate` and `useModuleOn` |
| `src/components/activity-list.tsx` | The list of audit log entries |
| `src/lib/api.ts` | `api` and `send`, which call the API with the officer token |
| `src/lib/runtime-config.ts` | `runtimeSetting`: a setting from `/config.js`, which the container writes when it starts |
| `src/lib/queries.ts` | Queries that two or more pages use, such as `useOverview` and `useModules` |
| `src/lib/format.ts` | Times, numbers, bytes and status tones |
| `src/lib/modules.ts` | The page, docs page, icon and label of each module |
| `src/lib/activity.ts` | The Activity timeline rows from each source, and the merge |
| `src/test/app.tsx` | `serve`, `openApp` and `stubBrowser`: render the whole dashboard at one path with the API answered from a table, for page tests |
| `src/lib/org.ts` | `useCurrentOrg`: the org in the URL |
| `src/lib/types/` | The shapes of the API responses, one file for each domain. `index.ts` exports all of them |

Put a part in `src/components/` or `src/lib/` only when two or more pages use it.

### Add a dashboard page

1. Write the page in `dashboard/src/pages/`. For a large page, make a folder with an `index.tsx` that exports the page.
2. Add one entry to `PAGES` in `src/pages/registry.tsx`, with a `description` of one short line and the `docs` page. The order of `PAGES` is the order in the sidebar. `src/pages/registry.test.ts` checks that the docs page and its anchor exist.
3. Add the types of the API responses to the domain file in `src/lib/types/`. If you add a file, export it from `src/lib/types/index.ts`.
4. Add a response for each API path the page reads to the file of its part in `dashboard/scripts/fixtures/`.
5. Add a row for the page to the page table in this file.
6. Add a test file for the page and add it to `PAGE_TESTS` in `src/pages/registry.test.ts`. See [Testing](./testing.md).
7. Run `npm run coverage` and `npm run build`.

These fields of a registry entry control who sees the page:

- `module`: the sidebar hides the page when the API says that this module is off for the org.
- `gate`: with `module`, the page shows a note with a link to Modules while the module is off. Without `gate`, the page opens and its API calls return 404.

An old path that opens another page goes in `REDIRECTS` in the same file.

## Superadmin space

The superadmin has a space of its own at `/admin`, outside every org, with its own sidebar. Its pages are in `dashboard/src/pages/admin/`, listed in `ADMIN_PAGES` in `registry.tsx`:

| Page | Path | Shows |
| --- | --- | --- |
| Overview | `/admin` | The orgs in numbers, the server, the orgs that need something (no officer role, near a limit, open errors), and the latest audit entries |
| Organizations | `/admin/orgs` | Every org with members, modules on, officer role and status: open it, set its officer role, remove it. The Discord servers with no org, to add one (needs the bot) |
| Limits | `/admin/limits` | What each org uses of its limits; Limits sets an org's limits. See [Limits](./limits.md) |
| Shared apps | `/admin/shared-apps` | The apps the deployment owns on This server (such as the vault), with tag, state and number of orgs: register, deploy, roll back, set secrets |
| Sub-modules | `/admin/submodules` | Each shared sub-module with its orgs, shared pages, passages and the pages that fail to crawl |
| Publishers | `/admin/publishers` | The orgs that may write public knowledge sources |
| Server | `/admin/server` | The host's load, memory and disk, the database size, the API container's memory and cap, the bot and the job queue, every 30 seconds |
| Services | `/admin/services` | Each container and host process that the host agent sees, with domains, memory, state and an Owner select. A name opens its state, Restart, Stop or Start, and its logs, for the services that the runner's `host_control` list or an app allows |
| Errors | `/admin/errors` | The open errors of every org and of the server |
| Audit log | `/admin/audit` | The audit log of all orgs, filtered by org |

```mermaid
flowchart LR
  L["/ (org list)"] -->|superadmin only| A["/admin"]
  O["/ORG pages"] -->|"switcher or top bar, superadmin only"| A
  OA["/ORG/admin (old path)"] --> A
  A -->|switcher or Open| O
```

- The org list shows a Superadmin entry to the superadmin, and then does not open the only org by itself. In an org, the org switcher and the top bar have a Superadmin link for the superadmin. In `/admin`, the switcher opens an org.
- Another officer who opens `/admin` sees a Not allowed page. The page asks only `GET /api/superadmin/check`.
- The pages use the `/api/superadmin/` routes. They check `SYS_ADMIN` only, so they work while the bot is down. The Discord servers list, adding an org and officer roles need the bot.
- `admin` is a reserved prefix (`RESERVED_PREFIXES` in `modules/organizations/service.py`), so no org has the path.

To add a page, write the page file in `pages/admin/` and add one entry to `ADMIN_PAGES`, with a `description` and a `docs` page, as for an org page.

## Member store

The member store is two open pages of `dashboard/`, outside the officer pages:

- `/store/<org>` shows the products in stock. A signed-in member also sees a cart, their points and their orders, and can place an order or sign out.
- `/store/<org>/login` signs a member in with Discord at `GET /api/auth/store_login?org=<org>&client=dashboard`. The API returns the member to `/store/<org>` on `DASHBOARD_URL`. If `DASHBOARD_URL` is not set, it returns them to `CLIENT_URL`.

## Godfather member page

`/godfather/<org>` lists the member's pods, next sessions, recent connections and the CLI commands, from `GET /api/compute/<org>/me`. When the member is not signed in, it links to `GET /api/auth/store_login?org=<org>&page=godfather&client=dashboard`, which returns them to `/godfather/<org>`.

These pages use the API session cookie, not the officer token. The order routes (`/api/storefront/<org>/members/...`) need the Discord session that the sign-in starts. The browser sends the cookie only when the dashboard and the API are on the same site.
