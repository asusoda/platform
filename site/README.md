# Platform site

The landing page and documentation for Platform, built with Next.js and Fumadocs.

```bash
npm install
npm run dev      # http://localhost:3000
npm run build
npm run check-diagrams   # mermaid.parse() on each diagram in the repo's Markdown files; CI runs it
```

- `scripts/sync-docs.ts` copies listed `docs/` pages into `content/docs/` as MDX on every dev run and build, so `docs/` stays the source.
- Site-only pages (introduction, quickstart, concepts) live in `content/docs/`.
- Landing: `app/(home)/page.tsx`, one block per file in `components/home/`. Builder orgs: `lib/orgs.ts` and `public/orgs/`.

Deploy on Vercel with the root directory set to `site`, or with the `site` compose service (`Dockerfile.site`), as in `docs/operations.md`, "Host the docs site".
