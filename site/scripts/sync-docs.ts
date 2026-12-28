// Copies the repo's docs/*.md into content/docs as MDX, so docs/ stays the only source. A mermaid block becomes
// a Mermaid component. An image line that points into site/public becomes a ThemeImage, which shows the -dark file of
// a -light image in dark mode.
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

interface Section {
  title: string;
  // Each page is its file in docs/ and its slug on the site.
  pages: [file: string, slug: string][];
}

const SITE_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const DOCS_DIR = path.resolve(SITE_DIR, '../docs');
const OUTPUT_DIR = path.resolve(SITE_DIR, 'content/docs');
// The file in docs/ of each page, for its link to the source on GitHub.
const SOURCES_FILE = path.resolve(SITE_DIR, 'lib/doc-sources.generated.json');

const GITHUB_URL = 'https://github.com/asusoda/platform/blob/main';
const PUBLIC_DIR = '../site/public/';
const FENCE = /^\s*(```+|~~~+)/;
const MERMAID_FENCE = /^\s*(```+|~~~+)mermaid\s*$/;

const SECTIONS: Record<string, Section> = {
  modules: {
    title: 'Modules',
    pages: [
      ['modules/calendar.md', 'calendar'],
      ['modules/discord-bot.md', 'discord-bot'],
      ['modules/feeds.md', 'feeds'],
      ['modules/godfather.md', 'godfather'],
      ['modules/knowledge.md', 'knowledge'],
      ['modules/leetcode.md', 'leetcode'],
      ['modules/points.md', 'points'],
      ['modules/hosting.md', 'hosting'],
      ['modules/store.md', 'store'],
      ['modules/uptime.md', 'uptime'],
    ],
  },
  codebase: {
    title: 'Codebase',
    pages: [
      ['getting-started.md', 'getting-started'],
      ['architecture.md', 'architecture'],
      ['data-model.md', 'data-model'],
      ['authentication.md', 'authentication'],
      ['integrations.md', 'integrations'],
      ['writing-a-module.md', 'writing-a-module'],
      ['testing.md', 'testing'],
      ['api-contract.md', 'api-contract'],
      ['operations.md', 'operations'],
      ['frontends.md', 'frontends'],
      ['alerts.md', 'alerts'],
      ['limits.md', 'limits'],
    ],
  },
  project: {
    title: 'Project',
    pages: [
      ['roadmap.md', 'roadmap'],
      ['performance.md', 'performance'],
      ['releases/v1.0.md', 'v1-0'],
    ],
  },
};

// The site route of each file in docs/.
const ROUTES = new Map([['README.md', '/docs']]);
for (const [section, { pages }] of Object.entries(SECTIONS)) {
  for (const [file, slug] of pages) ROUTES.set(file, `/docs/${section}/${slug}`);
}

async function main() {
  const sources: Record<string, string> = {};
  for (const [name, section] of Object.entries(SECTIONS)) {
    await writeSection(name, section);
    for (const [file, slug] of section.pages) sources[`${name}/${slug}.mdx`] = `docs/${file}`;
  }
  await writeJson(SOURCES_FILE, sources);
}

// The folder starts empty each time, so a page that left docs/ leaves the site too.
async function writeSection(name: string, { title, pages }: Section) {
  const folder = path.join(OUTPUT_DIR, name);
  await rm(folder, { recursive: true, force: true });
  await mkdir(folder, { recursive: true });
  for (const [file, slug] of pages) {
    const markdown = await readFile(path.join(DOCS_DIR, file), 'utf8');
    await writeFile(path.join(folder, `${slug}.mdx`), toMdx(markdown, file));
  }
  await writeJson(path.join(folder, 'meta.json'), { title, pages: pages.map(([, slug]) => slug) });
}

const writeJson = (file: string, value: unknown) => writeFile(file, `${JSON.stringify(value, null, 2)}\n`);

// goes line by line and only has to remember one thing: am i inside a code block right now? inside, touch nothing.
function toMdx(markdown: string, file: string): string {
  let title = '';
  let block: { fence: string; isMermaid: boolean; lines: string[] } | null = null;
  const body: string[] = [];
  for (const line of markdown.replace(/\r\n/g, '\n').split('\n')) {
    const fence = line.match(FENCE)?.[1];
    if (block) {
      block.lines.push(line);
      if (fence?.startsWith(block.fence)) {
        body.push(block.isMermaid ? mermaidTag(block.lines) : block.lines.join('\n'));
        block = null;
      }
    } else if (fence) {
      block = { fence, isMermaid: MERMAID_FENCE.test(line), lines: [line] };
    } else if (!title && line.startsWith('# ')) {
      // the page shows its title from the front matter, so the heading goes away. "# 1. Setup" is "Setup"
      title = line.slice(2).replace(/^\d+\.\s*/, '').trim();
    } else {
      body.push(convertLine(line, file));
    }
  }
  // a block that nobody closed still belongs to the page
  if (block && !block.isMermaid) body.push(...block.lines);
  return `---\ntitle: ${JSON.stringify(title)}\n---\n\n${body.join('\n').trim()}\n`;
}

// The lines have the two fences around them.
const mermaidTag = (lines: string[]) => `<Mermaid chart={${JSON.stringify(lines.slice(1, -1).join('\n'))}} />`;

function convertLine(line: string, file: string): string {
  // four spaces are a code block too
  if (line.startsWith('    ')) return line;
  return imageTag(line, file) ?? convertText(line, file);
}

// An image line whose target is in site/public, as a ThemeImage with its path on the site. Else null.
function imageTag(line: string, file: string): string | null {
  const match = line.match(/^!\[([^\]]*)\]\(([^)\s]+)\)\s*$/);
  if (!match) return null;
  const [, alt, target] = match;
  const imagePath = resolveFrom(file, target);
  if (!imagePath.startsWith(PUBLIC_DIR)) return null;
  const light = `/${imagePath.slice(PUBLIC_DIR.length)}`;
  const dark = light.replace(/-light(\.\w+)$/, '-dark$1');
  return `<ThemeImage alt={${JSON.stringify(alt)}} light={${JSON.stringify(light)}} dark={${JSON.stringify(dark)}} />`;
}

// in MDX a { or a < means code. in our docs its just text, and the build would break. so escape them, but not
// inside `backticks`. split with a group keeps the backtick parts too, and they are always the odd ones.
function convertText(line: string, file: string): string {
  return line
    .split(/(`+[^`]*`+)/)
    .map((part, index) => (index % 2 === 1 ? part : convertPlainText(part, file)))
    .join('');
}

// links must not be escaped either. thats why they are taken out first, replaced by a number, and put back at the end.
function convertPlainText(text: string, file: string): string {
  const links: string[] = [];
  const withoutLinks = text.replace(/\]\(([^)\s]+)\)/g, (_, target) => {
    links.push(rewriteLink(target, file));
    return `](\u0000${links.length - 1}\u0000)`;
  });
  return escapeText(withoutLinks).replace(/\u0000(\d+)\u0000/g, (_, index) => links[Number(index)]);
}

function escapeText(text: string): string {
  return text
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\{/g, '&#123;')
    .replace(/\}/g, '&#125;');
}

// A link relative to the page's file in docs/: its site route if the target is synced, else its GitHub URL.
function rewriteLink(target: string, file: string): string {
  if (/^[a-z]+:/i.test(target) || target.startsWith('#')) return target;
  const [targetPath, hash] = target.split('#');
  const targetFile = resolveFrom(file, targetPath);
  const url = ROUTES.get(targetFile) ?? `${GITHUB_URL}/${path.posix.join('docs', targetFile)}`;
  return hash ? `${url}#${hash}` : url;
}

// The path of a target from docs/, where the target is relative to the folder of a file in docs/.
const resolveFrom = (file: string, target: string) => path.posix.join(path.posix.dirname(file), target);

await main();
