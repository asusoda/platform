// Parses each mermaid block in the repo's Markdown files with mermaid.parse(), and exits 1 on a syntax error.
// mermaid sanitizes labels with DOMPurify, which needs a DOM, so the script gives it a jsdom window. CI runs it in
// the site job.
import { execFileSync } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';

const { window } = new JSDOM('');
Object.assign(globalThis, { window, document: window.document, DOMParser: window.DOMParser });
const { default: mermaid } = await import('mermaid');

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '../..');

const files = execFileSync('git', ['ls-files', '--', '*.md', '*.mdx'], { cwd: root, encoding: 'utf8' })
  .split('\n')
  .filter((file) => file && !file.startsWith('tests/contract/asu_fixtures/'));

interface Block {
  file: string;
  line: number;
  text: string;
}

function blocks(file: string, source: string): Block[] {
  const found: Block[] = [];
  let open: { fence: string; line: number; lines: string[] } | null = null;
  source.split('\n').forEach((line, i) => {
    const fence = line.match(/^\s*(```+|~~~+)(\w*)\s*$/);
    if (open) {
      if (fence && fence[1].startsWith(open.fence) && !fence[2]) {
        found.push({ file, line: open.line, text: open.lines.join('\n') });
        open = null;
      } else open.lines.push(line);
    } else if (fence && fence[2] === 'mermaid') {
      open = { fence: fence[1], line: i + 1, lines: [] };
    }
  });
  return found;
}

// a broken diagram doesnt break the build, the page just shows the raw text instead and nobody notices. so check them
// all here.
const all: Block[] = [];
for (const file of files) all.push(...blocks(file, await readFile(path.join(root, file), 'utf8')));

let failed = 0;
for (const block of all) {
  try {
    await mermaid.parse(block.text);
  } catch (error) {
    failed += 1;
    const message = error instanceof Error ? error.message : String(error);
    console.error(`${block.file}:${block.line}: ${message.split('\n').slice(0, 4).join('\n  ')}`);
  }
}

console.log(`${all.length - failed} of ${all.length} mermaid diagrams parse`);
process.exit(failed ? 1 : 0);
