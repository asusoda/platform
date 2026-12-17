# Authentication

This page tells you how callers sign in and how a route decides who may call it. The code is in `modules/auth/`.

## Credentials

| Credential | Who uses it | Made by |
| --- | --- | --- |
| Platform access token and refresh token | Officers in `dashboard/` | Discord sign-in at `/api/auth/login` |
| Session cookie | The same officers, and members who signed in with Discord | Flask, signed with `SECRET_KEY` |
| Clerk session token | Members on the public website storefront | Clerk |
| Machine token (`plat_...`) | Apps, agents and CLIs | An officer, the Godfather CLI sign-in, or OAuth on the MCP server |
| App token | Older integrations | `GET /api/auth/appToken`. Use a machine token for new work |

## Officer sign-in

1. The browser opens `GET /api/auth/login`. The API stores a random `state` in the session and sends the browser to Discord.
2. Discord sends the browser to `REDIRECT_URI` (`/api/auth/callback`) with a code.
3. The API checks `state` (a mismatch always fails with `oauth_state_mismatch`). It reads the user's officer roles with `BOT_TOKEN`. A guild that does not answer is skipped. No guild answering fails the sign-in.
4. An officer gets a one-time code (60 seconds) at `<CLIENT_URL>/auth/?code=...`. A non-officer gets `error=Unauthorized Access`.
5. The client sends the code to `POST /api/auth/exchange` and gets `access_token` and `refresh_token`.

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant D as Discord
  B->>A: GET /api/auth/login
  A-->>B: Redirect to Discord with state
  B->>D: Sign in and approve
  D-->>B: Redirect to REDIRECT_URI with code
  B->>A: GET /api/auth/callback with code and state
  A->>D: Get the Discord user
  A->>D: Read roles with BOT_TOKEN
  A-->>B: Redirect to CLIENT_URL/auth/ with a one-time code
  B->>A: POST /api/auth/exchange with the code
  A-->>B: access_token and refresh_token
```

- `?client=dashboard` uses `DASHBOARD_URL` instead of `CLIENT_URL`.
- No `BOT_TOKEN`, or no guild answers: 503.
- One-time codes live in process memory, so the API runs one gunicorn worker.

## Platform tokens

`modules/auth/tokens.py` signs tokens with RS256. The key pair is in `./data/jwt_private.pem` and `./data/jwt_public.pem`. The API makes the pair at the first start.

Caution: do not delete the key files. If you delete them, all tokens become invalid and every officer must sign in again.

- An access token is valid for 30 minutes. It has `username` and `discord_id`.
- A refresh token is valid for 7 days. The database keeps only its SHA-256 hash.
- `POST /api/auth/logout` deletes the refresh token and write the access token to `revoked_tokens`. A revoked token stays revoked after a restart and in every process.
- An app token is valid for 120 days and has `type: "app"` and the `discord_id` of the officer who made it. Officers list and revoke their app tokens at `/api/auth/appTokens`.

Clients use the status code to decide what to do:

- 401: the token is missing or invalid. Sign out.
- 403 on a token in the `Authorization` header: the token is expired. Call `POST /api/auth/refresh`, then send the request again.

A bad or expired token in the session cookie always gets 401.

## Machine tokens

The Connections page lists two kinds of callers:

| Kind | Who | Token |
| --- | --- | --- |
| Agents | MCP clients that signed in with OAuth (Claude, Cursor) | kind `oauth`, see [OAuth for MCP clients](#oauth-for-mcp-clients) |
| Services | bots, CI, scripts, the Sparky engine | kind `app`, made by an officer (`agent` and `cli` still work) |

- Make one with `POST /api/organizations/<id>/tokens` (`name`, `kind`, `scopes`, optional `expires_days`, `limits`). Revoke with `DELETE .../tokens/<id>`.
- `limits` narrows a connected service, such as `{"github": {"repos": ["my-org/*"], "tools": ["github.*issue*"]}}` ([integrations](./integrations.md#tools-for-agents)).
- The token shows once. The database keeps its SHA-256 hash and prefix.
- A token with `tokens:manage` can make child tokens with at most its own scopes, limits and expiry. Revoking a parent revokes its children (up to 5 levels).

- A machine token belongs to one org. A route for a different org refuses it with 403.
- A module declares its scopes with `scopes.declare(name, description, integration=None, uses=())` from `modules/auth/scopes.py`. `integration` names the service whose own tools the scope gives. `uses` names the services that the scope calls with the org's keys, such as `knowledge:read` and `embeddings`.
- `GET .../tokens` returns everything the Connections page needs: scopes, `integrations` (connected, scopes, tools, `remote`, `through`, `used_by`, limits), `groups`, `admin` and `presets` (read only, read and write, all).
- Officer routes do not accept a machine token. It is not a JWT, so they return 401.
- `GET /api/auth/machine/whoami` returns the org, name, kind and scopes of a token.

`machine_scope_required` checks a machine token in this order.

```mermaid
flowchart TD
  token["Authorization: Bearer plat_..."] --> known{"SHA-256 hash in machine_tokens, not revoked or expired?"}
  known -->|no| r401["401"]
  known -->|yes| scope{"Token has the scope of the route?"}
  scope -->|no| r403a["403"]
  scope -->|yes| org{"Org in the URL is the token's org?"}
  org -->|no| r403b["403"]
  org -->|yes| view["View runs with g.machine_caller"]
```

## OAuth for MCP clients

The MCP server is an OAuth 2.1 authorization server, so MCP clients connect without pasting a token. An officer signs in with Discord and approves an org, scopes and limits. The client gets a machine token of kind `oauth`. Code: `modules/mcp/` (`oauth*.py`, `client_auth.py`, `edges.py`). Follows the MCP spec of 2026-07-28.

- Public URL: `<ACCOUNTS_BASE_URL>/mcp`, or `MCP_PUBLIC_URL` when the MCP server has its own host.
- OAuth is on when that URL is HTTPS, or HTTP on `localhost`. Otherwise it logs a warning and serves tokens only.

To turn it on:

1. In the reverse proxy of the API host, forward `/mcp` and every path under it to the MCP server on port 8001. Do not remove the `/mcp` prefix.
2. Add `<public URL>/oauth/callback`, such as `https://api.thesoda.io/mcp/oauth/callback`, to the redirects of the Discord app (`CLIENT_ID`).
3. Set `SECRETS_KEY` if clients with a client secret must register. Public clients with PKCE do not need it.

With OAuth on, `/mcp` without a valid token returns 401 with `WWW-Authenticate: Bearer resource_metadata="...", scope="org:read"`. The client follows that to sign in.

| Route | Served by | Does |
| --- | --- | --- |
| `GET /.well-known/oauth-protected-resource/mcp` | API and MCP server | Protected resource metadata (RFC 9728). Names the public URL as the authorization server. `scopes_supported` is `org:read`, the scopes of a new connection |
| `GET /.well-known/oauth-authorization-server/mcp`, `GET /.well-known/oauth-authorization-server` | API and MCP server | Authorization server metadata (RFC 8414). The issuer is the public URL. A client that follows the MCP spec reads the first path. Composio reads only the second, and refuses the metadata unless the issuer is the public URL, so the second path has the same document |
| `POST /mcp/register` | MCP server | Registers a client. Returns `client_id`, and `client_secret` unless `token_endpoint_auth_method` is `none`. A client with a Client ID Metadata Document does not use it |
| `GET /mcp/authorize` | MCP server | Starts the sign-in. Needs PKCE with `S256` |
| `GET /mcp/oauth/login`, `GET /mcp/oauth/callback` | MCP server | Discord sign-in, then the consent page |
| `POST /mcp/oauth/consent` | MCP server | The officer approves or denies |
| `POST /mcp/token` | MCP server | Gives tokens for a code (`authorization_code`) or a refresh token (`refresh_token`). A key client sends `client_assertion` |
| `POST /mcp/revoke` | MCP server | Revokes the access token and the refresh token of a connection (RFC 7009). A key client sends `client_assertion` |

### Client ID Metadata Documents

A client can use the HTTPS URL of a JSON document about itself as its `client_id` (the MCP spec prefers this to `/mcp/register`). The server fetches, checks and caches it in `oauth_clients`.

- The URL is `https` with a path, no fragment, no credentials, no `.`/`..`, at most 2048 characters.

The fetch:

- The host must resolve only to public addresses. The server connects to an address that passed the check, so a second DNS lookup cannot send it to the private network. The certificate must match the host name.
- The server does not follow redirects. Any status other than 200 is an error.
- The server reads 5 KB at most and waits 5 seconds at most.

The document:

- Has `client_id` equal to the URL, `client_name`, `redirect_uris`, no `client_secret`.
- `token_endpoint_auth_method` is `none`, absent, or `private_key_jwt` ([Client keys](#client-keys)).
- `grant_types` includes `authorization_code`, `response_types` includes `code`.
- Cached for `max-age` (cap 24 hours, default 1 hour). Failed fetches are not cached.

The consent page names the client by the document's host. A registered client is marked as unverified, and a localhost redirect gets a warning.

### Client keys

A document client can sign in with a key pair: `private_key_jwt` (RFC 7523). The document holds public keys as `jwks` or `jwks_uri` (not both, no private members). Code: `modules/mcp/client_auth.py`.

At `/mcp/token` and `/mcp/revoke` the client sends a signed `client_assertion`. The server checks:

- The algorithm is one of RS256, RS384, RS512, PS256, PS384, PS512, ES256, ES384, ES512 and EdDSA. A shared secret algorithm, such as HS256, is refused.
- The signature matches a key of the client: the key with the `kid` of the JWT, of the key type of the algorithm.
- `iss` and `sub` are the `client_id`. `aud` is the public URL, or its `/token` or `/revoke` URL.
- `exp` is in the future and at most 5 minutes away, with 30 seconds of leeway.
- The `jti` was not used before. The `oauth_assertions` table keeps the hash of each `jti` until the assertion expires, for every process.

- `jwks_uri` is fetched like a document (20 KB cap). An unknown `kid` refetches, at most once a minute.
- A failed check gets 401 `invalid_client`.
- Registered clients cannot use `private_key_jwt`.

### The flow

```mermaid
sequenceDiagram
  participant C as MCP client
  participant M as MCP server
  participant D as Discord
  participant O as Officer
  C->>M: /mcp/authorize (PKCE S256)
  M->>D: /mcp/oauth/login, state in cookie
  D->>M: /mcp/oauth/callback
  M->>O: consent page: org, scopes, limits
  O->>M: approve
  M-->>C: code (5 min) + iss
  C->>M: /mcp/token with verifier
  M-->>C: plat_ (1 h) + platr_ (30 d)
```

1. The client sends the browser to `/mcp/authorize`. The server stores the request and sends the browser to `/mcp/oauth/login`.
2. `/mcp/oauth/login` puts a sign-in key in a cookie and sends the browser to Discord with the key as the `state`.
3. `/mcp/oauth/callback` checks the `state` against the cookie and gets the Discord user. It finds the active orgs where the user has the officer role. If there are none, it returns 403.
4. The consent page shows the client name, its redirect URI, the officer's orgs, every scope and the limits of each integration. The scopes that the client asked for are selected. The cookie now holds a new consent key, so only this browser can send the form.
5. On approve, the server sends the browser to the redirect URI with a code that is valid for 5 minutes. On deny, it sends `error=access_denied`. Both have `iss` (RFC 9207), the public URL.
6. The client sends the code and the PKCE verifier to `/mcp/token`. It gets an access token (`plat_...`, valid for 1 hour) and a refresh token (`platr_...`, valid for 30 days).

### Rules

- The access token is a machine token of kind `oauth` with the approving officer as `created_by`. Revoke it on the Connections page to disconnect the client.
- Consent groups scopes like the Connections page (`GROUPS` in `modules/auth/scopes.py`). A new scope without a group fails a test.
- Presets: what the client asked for, read, all but admin, all, none. The preset script runs under a CSP hash with `data-cfasync="false"` (Cloudflare Rocket Loader breaks it otherwise).
- Limits match Connections-page limits. Empty means no limit.
- A refresh rotates both tokens and keeps the token id. It can ask for fewer scopes, never more than approved (`invalid_scope`).
- Each refresh re-checks the officer role. If Discord is down, a check under 24 hours old still counts.
- An officer cannot make a token of kind `oauth` with `POST .../tokens`.
- The officer check always applies, also when `ACCESS_ENFORCE=false`.
- If a request has `resource` (RFC 8707), it must be the public URL or a path above it on the same origin, such as `https://api.thesoda.io`. A `resource` of another server gets `error=invalid_target`.
- A redirect URI must use HTTPS, or HTTP on `localhost`, `127.0.0.1` or `[::1]`, as the MCP spec says. App schemes such as `cursor://` are refused.
- The redirect URI of `/mcp/authorize` must be equal to a registered redirect URI. For HTTP on `localhost`, `127.0.0.1` or `[::1]`, the port can be different (RFC 8252, section 7.3). A local client such as Claude Code registers `http://localhost/callback` and asks for a random port when it runs. The host, path and query must be equal.
- The database keeps a SHA-256 hash of each key, code and refresh token. It keeps a client secret encrypted with `SECRETS_KEY`. Without `SECRETS_KEY`, only public clients can register.
- The server keeps up to 5000 clients from `/mcp/register` and, apart from those, up to 5000 cached metadata documents. The `mcp.cleanup_oauth` job deletes registered clients with no grant that were not used for 7 days, and cached documents with no grant and no open request at once.
- OAuth tokens open the MCP server. Other machine tokens open it too, as before.
- The `iss` parameter is on every redirect back to the client, also the errors that the SDK sends from `/mcp/authorize`.

### Origin check

`/mcp` refuses a disallowed `Origin` with 403 (DNS rebinding). Allowed: the public URL's origin and any localhost port. No `Origin` passes. Always on.

### Step-up

```mermaid
flowchart LR
  C["OAuth client calls a tool<br/>outside its scopes"] --> R["403 insufficient_scope<br/>scope=#lt;needed#gt;"]
  R --> S["client signs in again"]
  S --> O["officer approves the new scope"]
```

- New connections start with `org:read`. OAuth tokens see out-of-scope module tools with the scope they need.
- Refusals are audited with `details.step_up`.
- Other machine tokens and integration tools get no step-up. An out-of-scope tool looks unknown.
- Each sign-in is a new connection. The old one stays until it expires or is revoked.

### Client secrets

- A secret works in the Basic header or as `client_secret`, whatever method was registered. (The SDK records `client_secret_post` by default, which breaks RFC clients otherwise.)
- Header and form naming different clients: 401.
- More than one auth method in one request: 401.

### Refused requests

Clients show vague errors, so the server logs every refusal of `/register`, `/token` and `/revoke` as a warning (also sent to Sentry):

```
token request refused ip=... status=... answer=... request=...
```

- `request` holds safe fields only. Codes, verifiers, tokens, secrets and assertions are never logged. URLs are cut to scheme, host, port and path.
- Read them: `podman logs soda-mcp 2>&1 | grep "refused"`.

### Rate limits

Per client IP, per process. Over the limit: 429 with `Retry-After`. Values: `RATE_LIMITS` in `modules/mcp/oauth_rate_limit.py`.

- The IP comes from `X-Forwarded-For` only from trusted addresses (`127.0.0.1`, `::1`, the default gateway). Set `FORWARDED_ALLOW_IPS` if the proxy is elsewhere.
- Never `FORWARDED_ALLOW_IPS=*`. Clients could spoof their IP. The server refuses to start with it.

| Path under the public URL | Requests of one IP |
| --- | --- |
| `/register` | 10 an hour |
| `/authorize`, `/oauth/*` | 30 a minute each |
| `/token` | 60 a minute |
| `/revoke` | 30 a minute |

## Decorators

The decorators are in `modules/auth/decorators.py`. `officer_route`, `machine_route` and `member_view` in `modules/auth/routes.py` add the decorator, a database session and the org to a view.

| Decorator | The caller must have |
| --- | --- |
| `auth_required` | A platform token, from an officer of the org in the URL (`org_prefix` or `org_id`) |
| `dual_auth_required` | A Clerk token, or a platform token. It sets `request.clerk_user_email` to the Clerk email or to the token's `username` |
| `org_officer_required` | After `dual_auth_required`: an officer of the org in the URL |
| `superadmin_required` | A platform token whose `discord_id` is in `SYS_ADMIN` |
| `member_required` | A Discord session (`session["discord_id"]`) of a member of the org's server |
| `machine_scope_required(scope)` | A machine token with the scope. It sets `g.machine_caller` |

`error_handler` (`core/http/responses.py`) turns a `ServiceError` into `{"error": message}`. Anything else is a JSON 500 with an `error_id`. A crash in the view is a 500, not an auth refusal.

## Access checks

`modules/auth/access.py` lets a caller act on an org if they hold its officer role in Discord, or are the superadmin. Cached 60 seconds per Discord id.

| `ACCESS_ENFORCE` | Result |
| --- | --- |
| `false` (default) | request passes, logs `access decision=would_deny reason=...` |
| `true` | 403 (503 for `bot_unavailable`), logs `decision=deny` |

Always enforced, whatever the setting: superadmin routes, the OAuth `state` check, and `member_login` without a matching Clerk token. Public member lists always hide emails and student ids from non-officers.

Reasons: `not_org_officer`, `not_officer`, `not_superadmin`, `no_discord_id`, `no_platform_credential`, `bot_unavailable`, `oauth_state_mismatch`, `member_login_unverified`, `checkout_price_mismatch` (409).

Turn enforcement on once the log shows no `would_deny` from real callers.

## Members

- Clerk: `modules/auth/clerk.py` checks the token against `CLERK_SECRET_KEY` and `CLERK_AUTHORIZED_PARTIES` and gets the primary email. The email is the identity: the API finds the member by `users.email`.
- `POST /api/points/<org>/member_login` needs a Clerk token with the same email as the body. Without one it returns 403 and changes nothing, also while `ACCESS_ENFORCE` is false. It logs `member_login_unverified`.
- Store sign-in: `GET /api/auth/store_login?org=<prefix>` signs in with Discord (`identify`), sets `session["discord_id"]`, and returns to `<CLIENT_URL>/store/<prefix>` (`?page=godfather` returns to `/godfather/<prefix>`). A bad `state` always fails.
- `GET /api/points/<org>/member_profile` finds the member by the Discord session, else by the session of `member_login`. With a Discord session, it checks membership of the org's server as `member_required` does.
