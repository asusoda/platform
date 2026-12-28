// The components that a docs page can use: the ones of fumadocs, and our own two.
import defaultMdxComponents from 'fumadocs-ui/mdx';
import type { MDXComponents } from 'mdx/types';
import { Mermaid } from './mermaid';
import { ThemeImage } from './theme-image';

export function getMDXComponents(components?: MDXComponents) {
  return {
    ...defaultMdxComponents,
    Mermaid,
    ThemeImage: DocsImage,
    ...components,
  } satisfies MDXComponents;
}

// A picture in a docs page. scripts/sync-docs.ts writes only its files and its text.
function DocsImage(files: { light: string; dark: string; alt: string }) {
  return <ThemeImage {...files} width={640} height={300} className="h-auto w-full rounded-lg border" />;
}

export const useMDXComponents = getMDXComponents;

declare global {
  type MDXProvidedComponents = ReturnType<typeof getMDXComponents>;
}
