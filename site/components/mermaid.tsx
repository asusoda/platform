'use client';

// A mermaid diagram from a fenced block in docs/, drawn in the browser in the current theme. Until it is drawn, and
// when it has a syntax error, the page shows its text.
import { useTheme } from 'next-themes';
import { useEffect, useId, useState } from 'react';

export function Mermaid({ chart }: { chart: string }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, '');
  const { resolvedTheme } = useTheme();
  const [svg, setSvg] = useState('');

  useEffect(() => {
    // the theme can change while a diagram is still drawing. then the old drawing must not win
    let isCurrent = true;
    const draw = async () => {
      const { default: mermaid } = await import('mermaid');
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        fontFamily: 'inherit',
        theme: resolvedTheme === 'dark' ? 'dark' : 'neutral',
      });
      try {
        const { svg: drawn } = await mermaid.render(`mermaid-${id}`, chart);
        if (isCurrent) setSvg(drawn);
      } catch {
        if (isCurrent) setSvg('');
      }
    };
    void draw();
    return () => {
      isCurrent = false;
    };
  }, [chart, id, resolvedTheme]);

  if (!svg) return <pre className="text-xs">{chart}</pre>;
  return <div className="my-6 flex justify-center overflow-x-auto [&_svg]:max-w-full" dangerouslySetInnerHTML={{ __html: svg }} />;
}
