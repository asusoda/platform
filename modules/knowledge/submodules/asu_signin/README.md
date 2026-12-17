# knowledge.asu_signin

An officer signs in to ASU once (NetID, password, Duo) on Explore, Shared, ASU card. Platform keeps only the cookies (org secret `asu_session`). Two [knowledge.asu](../asu/README.md) live queries then read Sun Devil Central:

| Query | Parameters | Reads |
| --- | --- | --- |
| `clubs` | keywords (required) | The Sun Devil Central club directory |
| `club_events` | keywords (required) | The Sun Devil Central events |

## Files

| File | Holds |
| --- | --- |
| `__init__.py` | `SUBMODULE` |
| `content.py` | Registers the sign-in as `asu` in `modules/knowledge/content/signins.py` |
| `browser.py` | The `Browser` interface and `Chromium`, which runs headless Chromium through Playwright |
| `sso.py` | The sign-in on a page: the ASU form, Duo and its code, the Sun Devil Central sign-in link, and the check for a sign-in page |
| `sundevil_central.py` | The club and event URLs and extractors |
| `service.py` | Sign-in attempts, the saved session, page loads with it, and the `asu.session_expired` event |

## Surface

- Switch: `knowledge.asu_signin`. The sign-in and the two queries need it and `knowledge.asu` on. Migration `c5e7a9b1d3f4` turned it on for each org that had saved a sign-in.
- Routes: `GET`, `POST` and `DELETE /api/dashboard/<org>/submodules/asu/signin` in `modules/dashboard/api.py`. Sign-out works with the switch off, so the saved session can go.
- Secret: `asu_session`. Event: `asu.session_expired`.

- Needs Playwright (`uv sync --extra browser`, in the API image). Uses the [shared browser](../../../../docs/operations.md#run-the-shared-browser) when `BROWSER_URL` is set, else a local Chromium.
- `core/browser.py` allows public addresses only.
- Results are never added to knowledge. See [docs/integrations.md](../../../../docs/integrations.md#sign-in-to-asu).
