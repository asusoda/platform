// The page entry for the current URL, /<space>/<path>, from a list of pages.
import { useLocation } from 'react-router';

export function useCurrentEntry<T extends { path: string }>(pages: T[]): T | undefined {
  const { pathname } = useLocation();
  const path = pathname.split('/')[2] ?? '';
  return pages.find((page) => page.path === path);
}
