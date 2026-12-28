// Parses each mermaid block in the repo's Markdown files with mermaid.parse(), and exits 1 on a syntax error.
// mermaid sanitizes labels with DOMPurify, which needs a DOM, so the script gives it a jsdom window. CI runs it in
// the site job.
import { execFileSync } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';

interface Diagram {
  file: string;
  // the line of the fence that opens it
  line: number;
  text: string;
}

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
// Pages of asu.edu that the tests read. They are not our docs.
const FIXTURES_DIR = 'tests/contract/asu_fixtures/';
const ERROR_LINES = 4;

// a broken diagram doesnt break the build, the page just shows the raw text instead and nobody notices. so check them
// all here.
async function main() {
  const mermaid = await loadMermaid();
  const diagrams: Diagram[] = [];
  for (const file of listMarkdownFiles()) {
    diagrams.push(...findDiagrams(file, await readFile(path.join(REPO_ROOT, file), 'utf8')));
  }

  let failed = 0;
  for (const { file, line, text } of diagrams) {
    try {
      await mermaid.parse(text);
    } catch (error) {
      failed += 1;
      const message = error instanceof Error ? error.message : String(error);
      console.error(`${file}:${line}: ${message.split('\n').slice(0, ERROR_LINES).join('\n  ')}`);
    }
  }
  console.log(`${diagrams.length - failed} of ${diagrams.length} mermaid diagrams parse`);
  process.exit(failed ? 1 : 0);
}

// The import comes after the window, because mermaid looks for a DOM while it loads.
async function loadMermaid() {
  const { window } = new JSDOM('');
  Object.assign(globalThis, { window, document: window.document, DOMParser: window.DOMParser });
  const { default: mermaid } = await import('mermaid');
  return mermaid;
}

function listMarkdownFiles() {
  return execFileSync('git', ['ls-files', '--', '*.md', '*.mdx'], { cwd: REPO_ROOT, encoding: 'utf8' })
    .split('\n')
    .filter((file) => file && !file.startsWith(FIXTURES_DIR));
}

function findDiagrams(file: string, markdown: string): Diagram[] {
  const diagrams: Diagram[] = [];
  let open: { fence: string; line: number; lines: string[] } | null = null;
  for (const [index, line] of markdown.split('\n').entries()) {
    const [, fence, language] = line.match(/^\s*(```+|~~~+)(\w*)\s*$/) ?? [];
    if (!open) {
      if (language === 'mermaid') open = { fence, line: index + 1, lines: [] };
      continue;
    }
    const isEnd = fence?.startsWith(open.fence) && !language;
    if (isEnd) {
      diagrams.push({ file, line: open.line, text: open.lines.join('\n') });
      open = null;
    } else {
      open.lines.push(line);
    }
  }
  return diagrams;
}

await main();
