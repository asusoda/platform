"""The MCP servers of connected services that Platform passes tools through to. No Flask here.

A server entry says where the service's MCP server is, how to sign in with the org's saved keys, the scopes
that give its read-only and its other tools, and how to find the repo or page a call acts on. The keys stay
on the server; an agent sees only the tools.
"""

# github already wrote a good mcp server with a lot of tools. why write our own? so we just pass theirs through, and
# add what we need on top: the orgs key stays with us, and our tokens can be limited to some repos.

import os
import re
from collections.abc import Callable
from dataclasses import dataclass

from core import secrets
from core.hosting import runpod
from core.integrations import github
from modules.auth import machine_tokens, scopes
from modules.integrations import github_guard, oauth

MAX_ITEMS = 50
# The GitHub toolsets an agent gets. actions gives workflow runs and job logs
GITHUB_TOOLSETS = "context,repos,issues,pull_requests,users,actions"


@dataclass(frozen=True)
class RemoteServer:
    # The integration key; tool names start with it, as github.list_issues
    key: str
    url: Callable[[], str]
    # The headers that sign in with the org's keys, or None when the org has none
    headers: Callable[[object, int], dict[str, str] | None]
    read_scope: str
    write_scope: str
    # The target a call acts on, as owner/name, or None when the arguments name no single target
    target: Callable[[dict], str | None] = lambda arguments: None
    # The name of the token limit that lists the allowed targets, or None when the server has no target limit
    target_limit: str | None = None
    # The integration the server belongs to, when it differs from key, such as google for gmail
    of: str | None = None
    # Called as guard(org, headers, tool name, target, arguments) before a write runs; raises ToolError to refuse it
    guard: Callable[[object, dict[str, str], str, str | None, dict], None] | None = None
    # Called as target_check(arguments, allowed patterns) for a token with a target limit, after the target passed.
    # Returns why the other arguments could reach a target outside the limit, or None
    target_check: Callable[[dict, list[str]], str | None] | None = None

    @property
    def integration(self) -> str:
        return self.of or self.key


SERVERS: dict[str, RemoteServer] = {}


def register(server: RemoteServer) -> None:
    SERVERS[server.key] = server


# GitHub

REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/(?:[A-Za-z0-9_.-]+|\*)$")
TOOL_PATTERN = re.compile(r"^[a-z0-9_.*?-]{1,100}$")
# A GitHub account name and a repo name: one path segment each, never . or ..
OWNER_NAME = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
REPO_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")

scopes.declare("github:read", "Read the org's GitHub repos, issues, pull requests and Actions runs", "github")
scopes.declare(
    "github:write", "Create and change issues, pull requests, comments and files on GitHub (with confirm)", "github"
)


def _github_headers(db, org_id: int) -> dict[str, str] | None:
    token = secrets.get_secret(db, org_id, github.SECRET_NAME)
    if not token:
        return None
    return {
        "Authorization": f"Bearer {token}",
        "X-MCP-Toolsets": os.environ.get("GITHUB_MCP_TOOLSETS", GITHUB_TOOLSETS),
    }


def _github_target(arguments: dict) -> str | None:
    """owner/repo in lowercase, or None when either is missing or is not one valid name."""
    owner, repo = arguments.get("owner"), arguments.get("repo")
    if not isinstance(owner, str) or not isinstance(repo, str):
        return None
    if not OWNER_NAME.fullmatch(owner) or not REPO_NAME.fullmatch(repo) or repo in (".", ".."):
        return None
    return f"{owner}/{repo}".lower()


# Arguments that hold free text, which never goes into a GitHub URL path
FREE_TEXT = frozenset({"body", "content", "message", "title", "description", "comment", "query", "q", "text"})
# A .. path segment, a backslash, or an encoded dot or slash
PATH_ESCAPE = re.compile(r"(?:^|/)\.\.(?:/|$)|\\|%2e|%2f", re.IGNORECASE)
# A search qualifier that names a repo or an account, also negated
# the sneaky one. the token may only see repo A, so we check owner and repo. but the agent can also search for
# "repo:someone/private password" and never fill in those fields at all.
SEARCH_TARGET = re.compile(r"(?:^|[\s(])-?(?:repo|org|user|owner):", re.IGNORECASE)


# same idea with paths: "../../other/repo" in a file path could end up in a github url and walk out of the repo.
def _leaves_repo(value: object) -> bool:
    """Whether a value, or a string inside it, has a path part that leaves the named repo."""
    if isinstance(value, str):
        return bool(PATH_ESCAPE.search(value))
    if isinstance(value, list):
        return any(_leaves_repo(item) for item in value)
    if isinstance(value, dict):
        return any(_leaves_repo(item) for key, item in value.items() if key not in FREE_TEXT)
    return False


# checking owner/repo is not enough, there are other ways out. so go over every argument and ask: could this one
# point somewhere else?
def _check_github_target(arguments: dict, patterns: list[str]) -> str | None:
    """Why a call with a repo limit could reach another repo through its other arguments, or None."""
    owners = {pattern.split("/", 1)[0] for pattern in patterns}
    for key, value in arguments.items():
        if key in ("owner", "repo"):
            continue
        if key in ("query", "q"):
            if isinstance(value, str) and SEARCH_TARGET.search(value):
                return "A search with a repo limit cannot name a repo, org, user or owner"
            continue
        if key not in FREE_TEXT and _leaves_repo(value):
            return f"{key} has a path part that leaves the repo"
    organization = arguments.get("organization")
    if isinstance(organization, str) and organization.lower() not in owners:
        return f"This token may not act on the account {organization}"
    head = arguments.get("head")
    if isinstance(head, str) and ":" in head and head.split(":", 1)[0].lower() not in owners:
        return f"This token may not use a branch of {head.split(':', 1)[0]}"
    return None


def _check_list(value: object, name: str, pattern: re.Pattern, example: str) -> list[str]:
    if not isinstance(value, list) or not value or len(value) > MAX_ITEMS:
        raise machine_tokens.TokenError(f"{name} must be a list of 1 to {MAX_ITEMS} items")
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not pattern.match(item.strip().lower()):
            raise machine_tokens.TokenError(f"Not a valid {name} item: {item}. Example: {example}")
        if item.strip().lower() not in cleaned:
            cleaned.append(item.strip().lower())
    return cleaned


def _github_limits(value: object) -> dict:
    if not isinstance(value, dict) or set(value) - {"repos", "tools"}:
        raise machine_tokens.TokenError("github limits take repos and tools")
    given: dict[str, object] = {str(key): item for key, item in value.items()}
    cleaned = {}
    if given.get("repos") is not None:
        cleaned["repos"] = _check_list(
            given["repos"], "repos", REPO_PATTERN, "theaisocietyasu/bedrock or theaisocietyasu/*"
        )
    if given.get("tools") is not None:
        cleaned["tools"] = _check_list(given["tools"], "tools", TOOL_PATTERN, "github.*issue*")
    return cleaned


machine_tokens.declare_limits("github", ("repos", "tools"), _github_limits)

register(
    RemoteServer(
        key="github",
        url=lambda: os.environ.get("GITHUB_MCP_URL", "https://api.githubcopilot.com/mcp/"),
        headers=_github_headers,
        read_scope="github:read",
        write_scope="github:write",
        target=_github_target,
        target_limit="repos",
        guard=github_guard.check,
        target_check=_check_github_target,
    )
)


# RunPod

scopes.declare("runpod:read", "Read the org's RunPod pods, endpoints, templates, volumes and billing", "runpod")
scopes.declare(
    "runpod:write", "Create, change, start, stop and delete pods and endpoints on RunPod (with confirm)", "runpod"
)


def _runpod_headers(db, org_id: int) -> dict[str, str] | None:
    key = secrets.get_secret(db, org_id, runpod.SECRET_NAME)
    return {"Authorization": f"Bearer {key}"} if key else None


register(
    RemoteServer(
        key="runpod",
        url=lambda: os.environ.get("RUNPOD_MCP_URL", "https://mcp.getrunpod.io/"),
        headers=_runpod_headers,
        read_scope="runpod:read",
        write_scope="runpod:write",
    )
)


# Services that take an OAuth sign-in instead of a key. modules/integrations/oauth.py keeps the tokens.


def _oauth_headers(key: str) -> Callable[[object, int], dict[str, str] | None]:
    def headers(db, org_id: int) -> dict[str, str] | None:
        token = oauth.access_token(db, org_id, key)
        return {"Authorization": f"Bearer {token}"} if token else None

    return headers


register(
    RemoteServer(
        key="notion",
        url=lambda: os.environ.get("NOTION_MCP_URL", "https://mcp.notion.com/mcp"),
        headers=_oauth_headers("notion"),
        read_scope="notion:read",
        write_scope="notion:write",
    )
)
for _key, _url, _read, _write in (
    ("gmail", "https://gmailmcp.googleapis.com/mcp/v1", "gmail:read", "gmail:send"),
    ("drive", "https://drivemcp.googleapis.com/mcp/v1", "google:read", "google:write"),
    ("calendar", "https://calendarmcp.googleapis.com/mcp/v1", "google:read", "google:write"),
):
    register(
        RemoteServer(
            key=_key,
            url=lambda url=_url: url,
            headers=_oauth_headers("google"),
            read_scope=_read,
            write_scope=_write,
            of="google",
        )
    )
