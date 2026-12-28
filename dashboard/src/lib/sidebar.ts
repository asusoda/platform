// The collapsed state of the sidebar, kept in localStorage. Ctrl+B, Cmd+B or [ changes it.

import { useCallback, useEffect, useState } from 'react';

const KEY = 'platform.sidebar';

function loadCollapsed(): boolean {
  try {
    return localStorage.getItem(KEY) === 'collapsed';
  } catch {
    return false;
  }
}

// True when the key event comes from a field where the officer types text.
function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName);
}

export function useSidebarCollapsed(): [boolean, () => void] {
  const [collapsed, setCollapsed] = useState(loadCollapsed);
  const toggle = useCallback(() => setCollapsed((current) => !current), []);

  useEffect(() => {
    try {
      if (collapsed) localStorage.setItem(KEY, 'collapsed');
      else localStorage.removeItem(KEY);
    } catch {
      // Storage blocked: the state lasts until the tab closes
    }
  }, [collapsed]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      // shortcuts are annoying when they fire at the wrong time. so not while you type, not while a dialog is open,
      // and not ten times because you hold the key.
      if (event.defaultPrevented || event.repeat || event.altKey || event.shiftKey) return;
      const withCommand = event.ctrlKey || event.metaKey;
      const isCommandB = withCommand && event.key.toLowerCase() === 'b';
      const isBracket = event.key === '[' && !withCommand && !isTyping(event.target);
      if (!isCommandB && !isBracket) return;
      if (document.querySelector('dialog[open]')) return;
      event.preventDefault();
      toggle();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [toggle]);

  return [collapsed, toggle];
}
