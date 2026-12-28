// Sends dashboard errors to the API error log: errors thrown in the page, and API calls that got no answer
// or a status of 500 or more. A report that cannot be sent waits and goes with the next one.
import { ApiError, send } from './api';

const PATHS_WITHOUT_ORG = new Set(['login', 'auth', 'store']);
const REPEAT_MS = 60_000;
const MAX_WAITING = 20;
const RETRY_MS = 30_000;
const MAX_MESSAGE_CHARS = 2000;
const MAX_STACK_CHARS = 5000;

type Report = { kind: string; message: string; stack: string | null; page: string };

// a broken page can throw the same error on every render, thats hundreds in a second. so the same message goes out
// once a minute.
const lastSent = new Map<string, number>();
// funny problem: how do you report "the api is down" to the api? you cant. so keep it and send it when its back.
let waiting: { prefix: string; report: Report }[] = [];
let flushing = false;

function orgPrefix(): string | null {
  const first = location.pathname.split('/')[1] ?? '';
  return first && !PATHS_WITHOUT_ORG.has(first) ? first : null;
}

function describeError(error: unknown): { kind: string; message: string; stack: string | null } {
  if (error instanceof ApiError) return { kind: 'ApiError', message: error.message, stack: error.stack ?? null };
  if (error instanceof Error) return { kind: error.name || 'Error', message: error.message, stack: error.stack ?? null };
  return { kind: 'Error', message: String(error), stack: null };
}

async function flush(): Promise<void> {
  if (flushing) return;
  flushing = true;
  try {
    while (waiting.length) {
      const next = waiting[0];
      await send(`/api/dashboard/${next.prefix}/errors/report`, 'POST', next.report);
      waiting.shift();
    }
  } catch {
    // The API is still not reachable. The reports wait for the next try.
  } finally {
    flushing = false;
  }
}

// Records an error. Expected API answers below 500, such as a refused form, are not errors.
export function reportError(error: unknown, source: string): void {
  if (error instanceof ApiError && error.status > 0 && error.status < 500) return;
  const prefix = orgPrefix();
  if (!prefix) return;
  const { kind, message, stack } = describeError(error);
  const key = `${kind}:${message}`;
  const now = Date.now();
  if (now - (lastSent.get(key) ?? 0) < REPEAT_MS) return;
  lastSent.set(key, now);
  const page = `${location.pathname} (${source})`;
  const report = { kind, message: message.slice(0, MAX_MESSAGE_CHARS), stack: stack?.slice(0, MAX_STACK_CHARS) ?? null, page };
  waiting = [...waiting, { prefix, report }].slice(-MAX_WAITING);
  void flush();
}

export function startErrorReports(): void {
  window.addEventListener('error', (event) => reportError(event.error ?? event.message, 'page'));
  window.addEventListener('unhandledrejection', (event) => reportError(event.reason, 'promise'));
  window.setInterval(() => {
    if (waiting.length) void flush();
  }, RETRY_MS);
}
