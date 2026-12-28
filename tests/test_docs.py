"""The docs agree with the repo: links, anchors, paths, commands, page lists, redirects and retired names.

Each failure names the file and the line to change. Fenced code is skipped for links and names, but its make
and flask commands are checked.
"""

import posixpath
import re
import subprocess
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# Copied from their source with a LICENSE file, so not edited here
THIRD_PARTY = tuple(
    f"{path.parent.relative_to(ROOT).as_posix()}/" for path in sorted((ROOT / ".agents" / "skills").glob("*/LICENSE"))
)
SKIPPED = ("tests/contract/asu_fixtures/", *THIRD_PARTY)

# A backticked path that starts with one of these is a repo path
PATH_ROOTS = (
    ".agents/",
    ".github/",
    "alembic/",
    "apps/",
    "core/",
    "dashboard/",
    "deploy/",
    "docs/",
    "hosting/",
    "modules/",
    "site/",
    "skills/",
    "tests/",
)
# A placeholder or a pattern, not one path
PLACEHOLDER = re.compile(r"[<>{}*$\[\]]|\.\.\.")

# Names that the glossary retires, outside code. The glossary itself names them.
GLOSSARY = ".agents/skills/technical-writing/SKILL.md"
RETIRED = {
    r"\bsubmodules?\b": "sub-module",
    r"\bBedrock\b": "Platform",
}

FENCE = re.compile(r"^\s*(```+|~~~+)")
CODE_SPAN = re.compile(r"(`+)(.+?)\1")
LINK = re.compile(r"!?\[(?:[^\]\[]|\[[^\]]*\])*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FLASK = re.compile(r"flask --app main ([\w|]+)(?:[ \t]+([\w-]+))?([^\n`]*)")
MAKE = re.compile(r"(?:^|[\s`(;&|])make[ \t]+([a-z][\w-]*(?:[ \t]*\|[ \t]*[a-z][\w-]*)*)")
# Commands that Flask itself adds to every app
FLASK_BUILTINS = {"run", "shell", "routes"}


def _git_files(*patterns: str) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--", *patterns], cwd=ROOT, capture_output=True, text=True, check=True, timeout=60
    )
    return sorted(
        name for name in result.stdout.splitlines() if not name.startswith(SKIPPED) and (ROOT / name).is_file()
    )


DOCS = _git_files("*.md", "*.mdx")
MARKDOWN = [doc for doc in DOCS if doc.endswith(".md")]


@cache
def _lines(file: str) -> list[tuple[int, str, str | None]]:
    """Each line of a doc with its number and the language of its fenced block, or None outside one."""
    out = []
    fence, lang = None, None
    for number, line in enumerate((ROOT / file).read_text().splitlines(), 1):
        opener = FENCE.match(line)
        if fence:
            if opener and opener.group(1).startswith(fence) and not line.strip()[len(fence) :].strip():
                fence = None
            out.append((number, line, lang))
            continue
        if opener:
            fence, lang = opener.group(1), line.strip()[len(opener.group(1)) :].strip()
            out.append((number, line, lang))
            continue
        out.append((number, line, None))
    return out


def _without_comments(line: str) -> str:
    """The line with each HTML comment removed. An open comment runs to the end of the line."""
    kept = []
    while (start := line.find("<!--")) != -1:
        kept.append(line[:start])
        end = line.find("-->", start + 4)
        line = "" if end == -1 else line[end + 3 :]
    kept.append(line)
    return "".join(kept)


def _prose(file: str):
    """The lines outside fenced code, with code spans and HTML comments removed."""
    for number, line, lang in _lines(file):
        if lang is None:
            yield number, CODE_SPAN.sub("", _without_comments(line))


def _code(file: str):
    """The code spans of a doc, and its fenced lines outside diagrams with shell comments removed."""
    for number, line, lang in _lines(file):
        if lang == "mermaid":
            continue
        if lang is not None:
            yield number, re.sub(r"(^|\s)#.*", "", line)
        else:
            for match in CODE_SPAN.finditer(line):
                yield number, match.group(2)


def _slug(heading: str) -> str:
    """The anchor GitHub makes for a heading."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = text.replace("`", "").strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


@cache
def _anchors(file: str) -> set[str]:
    seen: dict[str, int] = {}
    anchors = set()
    for _, line, lang in _lines(file):
        match = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if lang is not None or not match:
            continue
        slug = _slug(match.group(1))
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchors.add(slug if count == 0 else f"{slug}-{count}")
    return anchors


@cache
def _make_targets() -> set[str]:
    return set(re.findall(r"^([a-zA-Z][\w-]*):", (ROOT / "Makefile").read_text(), re.M))


@cache
def _flask_commands() -> dict[str, set[str]]:
    """The commands of each `flask --app main` group in modules/cli.py."""
    source = (ROOT / "modules" / "cli.py").read_text()
    groups = dict(re.findall(r'^(\w+) = AppGroup\("([\w-]+)"', source, re.M))
    commands: dict[str, set[str]] = {name: set() for name in groups.values()}
    for var, command in re.findall(r'^@(\w+)\.command\("([\w-]+)"', source, re.M):
        commands[groups[var]].add(command)
    return commands


@cache
def _switch_keys() -> set[str]:
    from modules.manifest import SUBMODULES
    from modules.organizations.service import OPTIONAL_MODULES

    return set(OPTIONAL_MODULES) | {f"{module}.{name}" for module, names in SUBMODULES.items() for name in names}


@cache
def _job_names() -> set[str]:
    names = set()
    for path in [*ROOT.glob("modules/**/jobs.py"), *ROOT.glob("hosting/jobs.py"), *ROOT.glob("core/*.py")]:
        names.update(re.findall(r'@job\(\s*"([^"]+)"', path.read_text()))
    return names


def _sync_pages() -> dict[str, str]:
    """Each file in site/scripts/sync-docs.ts, by its file in docs/, with its site route."""
    source = (ROOT / "site" / "scripts" / "sync-docs.ts").read_text()
    pages = {}
    for section, body in re.findall(r"\n  (\w+): \{\n(.*?)\n  \},", source, re.S):
        for file, slug in re.findall(r"\['([^']+)', '([^']+)'\]", body):
            pages[file] = f"/docs/{section}/{slug}"
    return pages


def _site_routes() -> set[str]:
    """The synced routes and the hand-written pages in site/content/docs/."""
    routes = set(_sync_pages().values())
    for page in (ROOT / "site" / "content" / "docs").glob("*.mdx"):
        routes.add("/docs" if page.stem == "index" else f"/docs/{page.stem}")
    return routes


def _redirects() -> dict[str, str]:
    source = (ROOT / "site" / "next.config.ts").read_text()
    return dict(re.findall(r"'(/docs[^']*)':\s*'(/docs[^']*)'", source))


@pytest.mark.parametrize("file", DOCS)
def test_links_resolve(file):
    """Each relative link names a file, and each anchor a heading of that file."""
    problems = []
    for number, line in _prose_with_links(file):
        for target in LINK.findall(line):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            if file.endswith(".mdx"):
                route = target.split("#")[0].rstrip("/")
                if route.startswith("/docs") and route not in _site_routes():
                    problems.append(f"{file}:{number}: {target} is not a page of the site")
                continue
            if target.startswith("/"):
                problems.append(f"{file}:{number}: {target} is an absolute link; use a relative path")
                continue
            rel, _, anchor = target.partition("#")
            dest = (ROOT / file).parent / rel if rel else ROOT / file
            if not dest.exists():
                problems.append(f"{file}:{number}: {target} does not exist")
                continue
            if anchor and dest.suffix == ".md":
                dest_file = dest.resolve().relative_to(ROOT).as_posix()
                if anchor not in _anchors(dest_file):
                    problems.append(f"{file}:{number}: {dest_file} has no heading for #{anchor}")
    assert not problems, "\n".join(problems)


def _prose_with_links(file: str):
    """The lines outside fenced code, with code spans removed but link targets kept."""
    for number, line, lang in _lines(file):
        if lang is None:
            yield number, CODE_SPAN.sub("code", _without_comments(line))


@pytest.mark.parametrize("file", DOCS)
def test_backticked_paths_exist(file):
    """Each repo path in a code span names a file or folder. Paths with a placeholder are skipped."""
    problems = []
    for number, line, lang in _lines(file):
        if lang is not None:
            continue
        for match in CODE_SPAN.finditer(line):
            span = match.group(2).strip()
            if not span.startswith(PATH_ROOTS) or " " in span or PLACEHOLDER.search(span):
                continue
            path = re.split(r"[#:]", span)[0].rstrip(".,")
            if not (ROOT / path).exists():
                problems.append(f"{file}:{number}: `{span}` does not exist")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("file", DOCS)
def test_make_and_flask_commands_exist(file):
    """Each make target is in the Makefile, and each flask command, switch and job is real."""
    problems = []
    commands = _flask_commands()
    for number, code in _code(file):
        for group in MAKE.findall(code):
            for target in re.split(r"\s*\|\s*", group):
                if target not in _make_targets():
                    problems.append(f"{file}:{number}: make {target} is not a target in the Makefile")
        for groups, command, rest in FLASK.findall(code):
            for group in groups.split("|"):
                if group in FLASK_BUILTINS:
                    continue
                if group not in commands:
                    problems.append(f"{file}:{number}: flask --app main {group} is not a group in modules/cli.py")
                elif command and command not in commands[group]:
                    problems.append(f"{file}:{number}: flask --app main {group} {command} is not in modules/cli.py")
            for switches in re.findall(r"--(?:on|off)[ =]+([\w.,]+)", rest):
                for key in switches.split(","):
                    if key not in _switch_keys():
                        problems.append(f"{file}:{number}: {key} is not a module or sub-module switch")
            if command == "run":
                job = rest.split()[0] if rest.split() else ""
                if job and not PLACEHOLDER.search(job) and job not in _job_names():
                    problems.append(f"{file}:{number}: {job} is not a registered job")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("file", [doc for doc in MARKDOWN if doc != GLOSSARY])
def test_no_retired_names(file):
    """Prose uses the glossary terms of the technical-writing skill. Code, paths and links keep their names."""
    problems = []
    for number, line in _prose(file):
        text = re.sub(r"\]\([^)]*\)", "]", line)
        for pattern, use in RETIRED.items():
            for match in re.finditer(pattern, text):
                problems.append(f"{file}:{number}: '{match.group(0)}' is retired; write '{use}'")
    assert not problems, "\n".join(problems)


def test_each_docs_page_is_listed_and_synced():
    """Each page in docs/ is linked from docs/README.md and copied to the site by site/scripts/sync-docs.ts."""
    index = (ROOT / "docs" / "README.md").read_text()
    linked = {posixpath.normpath(target.split("#")[0]) for target in LINK.findall(index)}
    synced = _sync_pages()
    problems = []
    for page in _git_files("docs/*.md"):
        rel = page.removeprefix("docs/")
        if rel == "README.md":
            continue
        if rel not in linked:
            problems.append(f"Link docs/{rel} from docs/README.md")
        if rel not in synced:
            problems.append(f"Add docs/{rel} to a section in site/scripts/sync-docs.ts")
    for rel in synced:
        if not (ROOT / "docs" / rel).exists():
            problems.append(f"site/scripts/sync-docs.ts copies docs/{rel}, which does not exist")
    assert not problems, "\n".join(problems)


def test_dashboard_docs_links_are_site_pages():
    """Each `docs:` path in the dashboard page registry opens a page of the site."""
    source = (ROOT / "dashboard" / "src" / "pages" / "registry.tsx").read_text()
    routes = _site_routes()
    missing = sorted({page for page in re.findall(r"docs: '([^'#]+)", source) if f"/docs/{page}" not in routes})
    assert not missing, f"dashboard/src/pages/registry.tsx links docs pages that the site does not have: {missing}"


def test_redirects_point_at_site_pages():
    """Each redirect in site/next.config.ts goes to a page of the site, and no page is hidden by a redirect."""
    routes = _site_routes()
    problems = []
    for source, destination in _redirects().items():
        if destination.split("#")[0] not in routes:
            problems.append(f"site/next.config.ts redirects {source} to {destination}, which is not a page")
        if source in routes:
            problems.append(f"site/next.config.ts redirects {source}, which is a page; remove the redirect")
    assert not problems, "\n".join(problems)
