// Sends a request for the Markdown of a docs page to the route that has it.
import { NextRequest, NextResponse } from 'next/server';
import { isMarkdownPreferred, rewritePath } from 'fumadocs-core/negotiation';
import { docsContentRoute, docsRoute } from '@/lib/shared';

const { rewrite: rewriteDocs } = rewritePath(
  `${docsRoute}{/*path}`,
  `${docsContentRoute}{/*path}/content.md`,
);
const { rewrite: rewriteSuffix } = rewritePath(
  `${docsRoute}{/*path}.md`,
  `${docsContentRoute}{/*path}/content.md`,
);

// same url, two readers. a person wants the page, an agent wants plain markdown. so either you put .md at the end,
// or you say in the Accept header that you like markdown, and you get the text without all the html.
export default function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const suffixPath = rewriteSuffix(pathname);
  if (suffixPath) return NextResponse.rewrite(new URL(suffixPath, request.nextUrl));

  const markdownPath = isMarkdownPreferred(request) && rewriteDocs(pathname);
  if (markdownPath) {
    // this URL has two representations, selected by `Accept`. Vary tells a cache to keep both
    return NextResponse.rewrite(new URL(markdownPath, request.nextUrl), { headers: { Vary: 'Accept' } });
  }
  return NextResponse.next();
}
