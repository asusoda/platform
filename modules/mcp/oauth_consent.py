"""The HTML of the MCP OAuth pages: a page with a message, and the consent form. No Flask here."""

import base64
import hashlib
import html
from dataclasses import dataclass, field
from urllib.parse import urlparse

from starlette.responses import HTMLResponse

from core.integrations import registry
from modules.auth import machine_tokens
from modules.auth import scopes as scope_info
from modules.auth.scopes import SCOPES
from modules.mcp import oauth, oauth_clients
from modules.organizations.models import Organization

# The presets and the All and None buttons of the consent page. The buttons stay hidden when scripts do not run,
# and the check boxes work without them. The script tag has data-cfasync="false": Cloudflare Rocket Loader otherwise
# changes its type and runs it from a loader script that the CSP blocks, so the script does not run.
SCRIPT = """(() => {
  const boxes = [...document.querySelectorAll('input[name=scope]')];
  const presets = [...document.querySelectorAll('[data-preset]')];
  const update = () => {
    const on = new Set(boxes.filter((b) => b.checked).map((b) => b.value));
    document.getElementById('chosen').textContent = on.size + ' of ' + boxes.length + ' scopes chosen';
    for (const group of document.querySelectorAll('details.group')) {
      const own = [...group.querySelectorAll('input[name=scope]')];
      group.querySelector('.count').textContent = own.filter((b) => b.checked).length + ' of ' + own.length;
    }
    for (const button of presets) {
      const names = button.dataset.preset.split(' ').filter(Boolean);
      button.setAttribute('aria-pressed', String(names.length === on.size && names.every((n) => on.has(n))));
    }
  };
  for (const button of presets) {
    button.addEventListener('click', () => {
      const names = new Set(button.dataset.preset.split(' '));
      for (const b of boxes) b.checked = names.has(b.value);
      for (const group of document.querySelectorAll('details.group')) {
        if (group.querySelector('input[name=scope]:checked')) group.open = true;
      }
      update();
    });
  }
  for (const button of document.querySelectorAll('[data-fill]')) {
    button.addEventListener('click', (event) => {
      event.preventDefault();
      const group = button.closest('details');
      for (const b of group.querySelectorAll('input[name=scope]')) b.checked = button.dataset.fill === 'all';
      group.open = true;
      update();
    });
  }
  for (const b of boxes) b.addEventListener('change', update);
  for (const e of document.querySelectorAll('[data-js]')) e.hidden = false;
  update();
})();"""
# the page allows exactly one script, the one with this hash. so even if somebody gets html into the page, the
# browser doesnt run it.
SCRIPT_HASH = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()

STYLE = """
[hidden] { display: none !important; }
.presets { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; margin: 0.5rem 0; }
.presets button[aria-pressed=true] { background: #1f6feb; color: #fff; border-color: #1f6feb; }
button { font: inherit; padding: 0.25rem 0.75rem; border: 1px solid #888; border-radius: 0.25rem; background: #f6f6f6;
  cursor: pointer; }
button[value=approve] { background: #1f6feb; color: #fff; border-color: #1f6feb; }
#chosen { color: #555; font-size: 0.9rem; }
details.group { border: 1px solid #ddd; border-radius: 0.375rem; margin: 0.5rem 0; padding: 0 0.75rem; }
details.group > summary { cursor: pointer; padding: 0.5rem 0; display: flex; gap: 0.5rem; align-items: center; }
details.group > summary::before { content: "\\25B8"; color: #777; }
details.group[open] > summary::before { content: "\\25BE"; }
details.group > summary .title { font-weight: 600; flex: 1; }
details.group > summary .count { color: #555; font-size: 0.9rem; }
details.group > summary button { font-size: 0.8rem; padding: 0 0.5rem; }
details.group > p { margin: 0 0 0.5rem; color: #555; font-size: 0.9rem; }
label.scope { display: flex; gap: 0.5rem; align-items: flex-start; padding: 0.375rem 0; border-top: 1px solid #eee; }
label.scope input { margin-top: 0.3rem; }
label.scope .about { display: block; color: #444; font-size: 0.9rem; }
label.scope .uses { display: block; color: #777; font-size: 0.8rem; }
.tag { font-size: 0.75rem; padding: 0 0.375rem; border-radius: 0.25rem; margin-left: 0.25rem; }
.tag.read { background: #e6f4ea; color: #1e6b34; }
.tag.write { background: #fff4e5; color: #8a4b00; }
.tag.admin { background: #fde7e9; color: #a1001c; }
"""

HEADERS = {
    "Cache-Control": "no-store",
    "X-Frame-Options": "DENY",
    # No form-action: browsers apply it to the redirect after the form, and redirect URIs can use any scheme
    "Content-Security-Policy": (
        f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{SCRIPT_HASH}'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
}
WARNING = 'style="padding: 0.75rem; border: 1px solid #b26a00; background: #fff4e5"'


@dataclass(frozen=True)
class ConsentForm:
    """What the officer sent with the consent form. A form with an error shows it again."""

    org: str = ""
    scopes: list[str] = field(default_factory=list)
    limits: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    # The text of each limit field, as typed
    limit_texts: dict[str, str] = field(default_factory=dict)


def limit_field(integration: str, name: str) -> str:
    """The name of the input of one limit."""
    return f"limit:{integration}:{name}"


def html_page(title: str, body: str, status: int = 200, width: str = "36rem") -> HTMLResponse:
    """A page with the headers of every OAuth page. body is HTML, so escape what goes in it."""
    document = (
        '<!doctype html><html><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>'
        f'</head><body style="font-family: system-ui, sans-serif; max-width: {width}; margin: 4rem auto; '
        f'padding: 0 1rem; line-height: 1.5">{body}</body></html>'
    )
    return HTMLResponse(document, status_code=status, headers=HEADERS)


def message_page(message: str, status: int) -> HTMLResponse:
    """A page that says one thing, such as why the sign-in stopped."""
    return html_page("Platform sign-in", f"<p>{html.escape(message)}</p>", status)


def _render_limits(texts: dict[str, str]) -> str:
    titles = _integration_titles()
    groups = []
    for integration, names in sorted(machine_tokens.LIMIT_NAMES.items()):
        groups.append(f"<p><strong>{html.escape(titles.get(integration, integration))}</strong></p>")
        for name in names:
            key = limit_field(integration, name)
            groups.append(
                '<label style="display: block; margin: 0.25rem 0">'
                f"<code>{html.escape(name)}</code> "
                f'<input type="text" name="{html.escape(key)}" '
                f'value="{html.escape(texts.get(key, ""))}" style="width: 100%"></label>'
            )
    if not groups:
        return ""
    return (
        "<fieldset><legend>Limits (optional)</legend>"
        "<p>Limit the tools of a connected service, as on the Connections page. Separate items with commas. "
        "Leave a field empty for no limit. Example: <code>my-org/*</code> for repos, "
        "<code>github.*issue*</code> for tools.</p>"
        f"{''.join(groups)}</fieldset>"
    )


# anybody can register a client and call it "Claude". so we have to be honest on this page about what we really
# know. for a client with a url we know the host, for the others we know nothing but a name they picked themselves.
def _render_client(client_id: str, name: str) -> str:
    """Who the client is. A metadata document client is the host of its client_id URL; a registered one is not known."""
    host = oauth_clients.client_host(client_id)
    if host is None:
        return (
            f"<p {WARNING}>This client registered itself, so Platform cannot check that it is {name}. "
            "Approve only if you started this connection.</p>"
        )
    return (
        f"<p>Client: <strong>{html.escape(host)}</strong>. Platform read the name and addresses of this client "
        f"from <code>{html.escape(client_id)}</code>.</p>"
    )


def _render_redirect(redirect_uri: str, name: str) -> str:
    """Where the code goes, with the host name first. A warning for an address on this computer."""
    parsed = urlparse(redirect_uri)
    where = parsed.hostname or parsed.scheme
    text = (
        f"<p>After you approve, Platform sends the browser to <strong>{html.escape(where)}</strong> "
        f"(<code>{html.escape(redirect_uri)}</code>).</p>"
    )
    if (parsed.hostname or "") in oauth.LOOPBACK_HOSTS:
        text += (
            f"<p {WARNING}>This address is on your computer. Any program on your computer can use it "
            f"and say that it is {name}. Approve only if you started this connection in {name} a moment ago.</p>"
        )
    return text


def list_scope_groups() -> list[tuple[str, str, list[str]]]:
    """The scopes of the consent page as (title, note, scopes): the groups of scopes.groups(), then each integration."""
    groups = [(title, "", names) for title, names in scope_info.groups()]
    by_integration: dict[str, list[str]] = {}
    for scope, integration in scope_info.INTEGRATION_SCOPES.items():
        by_integration.setdefault(integration, []).append(scope)
    titles = _integration_titles()
    note = "Tools of this connected service. The org sets its keys on the Integrations page."
    for integration in sorted(by_integration, key=lambda key: titles.get(key, key).lower()):
        names = sorted(by_integration[integration], key=lambda scope: (not scope_info.is_read(scope), scope))
        groups.append((titles.get(integration, integration), note, names))
    return groups


def _integration_titles() -> dict[str, str]:
    return {key: integration.title for key, integration in registry.INTEGRATIONS.items()}


def _render_scope(scope: str, checked: bool, titles: dict[str, str]) -> str:
    """One check box: the scope name, a read, write or admin tag, the description and the integrations it uses."""
    if scope in scope_info.ADMIN:
        kind = "admin"
    elif scope_info.is_read(scope):
        kind = "read"
    else:
        kind = "write"
    integrations = [titles.get(key, key) for key in scope_info.SCOPE_USES.get(scope, ())]
    uses = f'<span class="uses">Uses {html.escape(", ".join(integrations))}</span>' if integrations else ""
    return (
        '<label class="scope">'
        f'<input type="checkbox" name="scope" value="{html.escape(scope)}"{" checked" if checked else ""}>'
        f'<span><code>{html.escape(scope)}</code><span class="tag {kind}">{kind}</span>'
        f'<span class="about">{html.escape(SCOPES[scope])}</span>{uses}</span></label>'
    )


def _render_presets(requested: list[str]) -> str:
    """The buttons that choose many scopes at once. None chooses no scope."""
    presets = [(f"Asked for by the client ({len(requested)})", requested)] if requested else []
    presets += [(f"{label} ({len(names)})", names) for label, names in scope_info.presets().values()]
    presets.append(("None", []))
    buttons = "".join(
        f'<button type="button" data-preset="{html.escape(" ".join(names))}">{html.escape(label)}</button>'
        for label, names in presets
    )
    return f'<div class="presets" data-js hidden><span>Presets:</span>{buttons}<span id="chosen"></span></div>'


def _render_scope_group(title: str, note: str, names: list[str], picked: set[str], titles: dict[str, str]) -> str:
    """One group of check boxes. It is open when it has a chosen scope."""
    chosen = sum(1 for scope in names if scope in picked)
    boxes = "".join(_render_scope(scope, scope in picked, titles) for scope in names)
    return (
        f'<details class="group"{" open" if chosen else ""}><summary>'
        f'<span class="title">{html.escape(title)}</span>'
        f'<span class="count">{chosen} of {len(names)}</span>'
        '<span data-js hidden><button type="button" data-fill="all">All</button> '
        '<button type="button" data-fill="none">None</button></span></summary>'
        f"{f'<p>{html.escape(note)}</p>' if note else ''}"
        f"{boxes}</details>"
    )


def _render_scopes(picked: set[str], requested: list[str]) -> str:
    """The presets, then the scopes in groups."""
    titles = _integration_titles()
    groups = [_render_scope_group(title, note, names, picked, titles) for title, note, names in list_scope_groups()]
    return (
        "<fieldset><legend>Scopes</legend>"
        f"{_render_presets(requested)}"
        "<p>Read scopes change nothing. Admin scopes give tokens, secrets, keys or the access tokens of members. "
        "The <em>Read only</em> and <em>Read and write</em> presets do not choose them. "
        "Open a group to see or change its scopes.</p>"
        f"{''.join(groups)}</fieldset>"
    )


def consent_page(db, row, consent_key: str, error: str | None = None, sent: ConsentForm | None = None) -> HTMLResponse:
    """The consent form. sent keeps the org, scopes and limit texts of a form with an error."""
    info = oauth_clients.find_client(db, str(row.client_id)) or {}
    name = html.escape(oauth_clients.client_name(info))
    orgs = (
        db.query(Organization)
        .filter(Organization.id.in_(row.officer_org_ids or []), Organization.is_active.is_(True))
        .order_by(Organization.name)
        .all()
    )
    requested = sorted(set(oauth.to_strings(row.requested_scopes)) & set(SCOPES))
    picked = set(sent.scopes) if sent else set(requested)
    sent = sent or ConsentForm()
    options = "".join(
        f'<option value="{org.id}"{" selected" if str(org.id) == sent.org else ""}>'
        f"{html.escape(org.name)} ({html.escape(org.prefix)})</option>"
        for org in orgs
    )
    notice = f'<p style="color: #b00020">{html.escape(error)}</p>' if error else ""
    body = (
        f"<style>{STYLE}</style>"
        f"<h1>Connect {name} to Platform</h1>"
        f"{_render_client(str(row.client_id), name)}"
        f"<p><strong>{name}</strong> asks for a token to call the tools of an org. "
        "It gets the scopes that you choose and sees only that org.</p>"
        f"{_render_redirect(str(row.redirect_uri), name)}"
        f"{notice}"
        f'<form method="post" action="{html.escape(oauth.public_path())}/oauth/consent">'
        f'<input type="hidden" name="consent" value="{html.escape(consent_key)}">'
        f'<p><label>Org <select name="org">{options}</select></label></p>'
        f"{_render_scopes(picked, requested)}"
        f"{_render_limits(sent.limit_texts)}"
        '<p><button type="submit" name="action" value="approve">Approve</button> '
        '<button type="submit" name="action" value="deny">Deny</button></p>'
        "</form>"
        "<p>The connection shows on the Connections page of the org with the kind <code>oauth</code>. "
        "Revoke it there to disconnect the client. If you stop being an officer of the org, "
        "the connection stops at its next refresh, within an hour. If Discord cannot be reached then, "
        "it can continue for up to 24 hours more.</p>"
        f'<script data-cfasync="false">{SCRIPT}</script>'
    )
    return html_page(f"Connect {oauth_clients.client_name(info)}", body, 400 if error else 200, width="44rem")
