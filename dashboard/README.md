# Dashboard

Officer dashboard for Platform: the pages officers use to see and control one org, and the superadmin space at `/admin`. Vite, React, Tailwind and TanStack Query.

```bash
cp .env.example .env   # VITE_API_URL
npm install
npm run dev
npm test
npm run coverage       # tests with the coverage floors in vite.config.ts, as in CI
npm run build          # tsc, then vite build to dist/
npm run screenshots    # images for the landing page, see docs/frontends.md
npm run demo-video     # the demo video for the landing page, see docs/frontends.md
npm run perf           # long lists: time of each step and long tasks
```

## Layout

```
src/
  main.tsx, app.tsx        start the app; app.tsx makes the routes from pages/registry.tsx
  index.css                theme tokens
  components/
    ui/                    shared parts, imported from components/ui: layout (page header, back link, cards,
                           stats), data (tables, badges), controls (buttons, text and link buttons, segmented
                           choices, fields), feedback (empty, loading and error states, notes, banners, long
                           lists), overlays (dialogs, drawers, form footers)
    tabs.tsx               TabBar and useTabParam
    tooltip.tsx            Tooltip and Kbd
    module-gate.tsx        the note for a module that is off
    shell/                 the frame around every page: frame (sidebar, top bar, page), sidebar, crumbs, theme-switch,
                           and org-shell, which fills the frame of an org from pages/registry.tsx
    auth-frame.tsx         the frame of the sign-in, sign-in return and org list pages
    built-by.tsx           the marks of the orgs that build Platform
    activity-list.tsx, org-mark.tsx, logo.tsx, brand-icons.tsx
  lib/
    api.ts, auth.ts        API client and sign-in tokens
    runtime-config.ts      the settings in /config.js, which the container writes when it starts
    queries.ts             queries that two or more pages use
    links.ts               repo, docs and landing page links, and the orgs that build Platform
    sidebar.ts             the collapsed state of the sidebar and its shortcut
    draft.ts               useDraft, the values of a form while the officer types
    modules.ts             the page, docs page, icon and label of each module
    activity.ts            the Activity timeline rows and their merge
    format.ts, branding.ts, theme.ts, org.ts
    types/                 API response shapes, one file for each domain
  pages/
    registry.tsx           every org page: path, label, description, docs page, icon, section, module, component
    <page>.tsx             a small page
    <page>/index.tsx       a large page; the other files in the folder are its parts
  test/app.tsx             renders the whole dashboard at one path with the API answered from a table
public/orgs/               logos for the org marks
scripts/
  screenshots.ts           screenshots for the landing page
  perf.ts                  timing and long tasks of the long lists
  demo-video/              the demo video for the landing page: index records, then renders. story is what happens in it
  browser.ts               what the three share: the built dashboard on a port, and fixtures that answer the API
  fixtures/                API responses for a fictional org, one file for each part of the API. large.ts has long lists
```

Node runs the TypeScript in `scripts/` directly, so those files use only types that Node can remove. `npm run typecheck` checks them with `scripts/tsconfig.json`.

To add a page, write the page file and add one entry to `PAGES` in `src/pages/registry.tsx`. See [docs/frontends.md](../docs/frontends.md) for all the steps, the routes, sign-in and deployment.
