// Calls the API with the access token, and gets a new token when the old one is over.
import { tokens } from './auth';
import { runtimeSetting } from './runtime-config';

export const API_URL =
  (runtimeSetting('VITE_API_URL') ?? (import.meta.env.VITE_API_URL as string | undefined))?.replace(/\/$/, '') ??
  'http://localhost:8000';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

// picture it: you open the page after lunch, six requests go out, the token is old, and all six get a 401. without
// this, six refreshes would run at the same time for the same thing. so the first one starts the refresh and the
// other five just wait for that same promise.
// One refresh at a time: requests that fail together wait for the same new access token.
let refreshing: Promise<boolean> | null = null;

function refresh(): Promise<boolean> {
  refreshing ??= refreshOnce().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function refreshOnce(): Promise<boolean> {
  const refreshToken = tokens.refresh();
  if (!refreshToken) return false;
  const response = await fetch(`${API_URL}/api/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!response.ok) return false;
  const body = (await response.json()) as { access_token: string };
  tokens.set(body.access_token);
  return true;
}

const UNREACHABLE =
  'Could not reach the API. It may be restarting or have stopped mid-request. Check the server logs, then try again.';

// The JSON body of a response, or null when it is empty or not JSON, such as a proxy error page.
function parseBody(text: string): { error?: string; message?: string } | null {
  try {
    return text ? JSON.parse(text) : null;
  } catch {
    return null;
  }
}

// Officer routes answer an expired access token with 403 and this message, other routes with 401.
const EXPIRED_MESSAGE = 'Token is expired!';

async function isAccessExpired(response: Response): Promise<boolean> {
  if (response.status === 401) return true;
  if (response.status !== 403 || !tokens.refresh()) return false;
  return parseBody(await response.clone().text())?.message === EXPIRED_MESSAGE;
}

// Sends a request with the access token, refreshing it once when the API says the token is expired.
// retried is there so we dont go in circles. new token and still a 401? then its really a no.
async function request(path: string, init: RequestInit, retried = false): Promise<Response> {
  const headers = new Headers(init.headers);
  const access = tokens.access();
  if (access) headers.set('Authorization', `Bearer ${access}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    // fetch rejects only when no response arrived: the API is down, restarting, or the connection dropped.
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!retried && (await isAccessExpired(response)) && (await refresh())) return request(path, init, true);
  return response;
}

function toApiError(response: Response, body: { error?: string; message?: string } | null): ApiError {
  if (response.status === 401) tokens.clear();
  return new ApiError(body?.error ?? body?.message ?? fallbackMessage(response.status), response.status);
}

// The message for a response with no JSON error. 502 to 524 come from the proxy in front of the API.
function fallbackMessage(status: number): string {
  if (status >= 502 && status <= 524) return `The API did not answer (${status}). It may be restarting or the request took too long.`;
  return `Request failed (${status})`;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init);
  const body = parseBody(await response.text());
  if (!response.ok) throw toApiError(response, body);
  return body as T;
}

// A binary response, such as a file attachment, as a Blob.
export async function apiBlob(path: string, init: RequestInit = {}): Promise<Blob> {
  const response = await request(path, init);
  if (!response.ok) throw toApiError(response, parseBody(await response.text()));
  return response.blob();
}

export const send = <T>(path: string, method: string, body?: unknown) =>
  api<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });

export function loginUrl(): string {
  return `${API_URL}/api/auth/login?client=dashboard`;
}

export async function exchangeLoginCode(code: string): Promise<void> {
  const body = await send<{ access_token: string; refresh_token: string }>('/api/auth/exchange', 'POST', { code });
  tokens.set(body.access_token, body.refresh_token);
}
