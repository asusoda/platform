"""Sorts tools into layers. No Flask here.

The base domains are the same in every org, and an agent sees their tools in the tool list. The tools of a
service the org connected (GitHub, RunPod, Notion, Google) are in the list under the service's name. A module's
tools sit under the base: an agent finds them with modules.list and runs them with modules.call. Every tool
also runs by its own name.

The guide tool serves the skills in skills/ at the repo root: how to use Platform MCP for a task.
"""

# why layers? if an agent saw every tool of every module at once, it would read thousands of words before doing
# anything. so: the base is always there, a connected service is there once you connected it, and modules only open
# when the agent asks.

from collections import Counter
from pathlib import Path

import yaml

from core.tools import ToolSpec
from modules import manifest
from modules.integrations.servers import SERVERS

BASE = ("org", "activity", "members", "discord", "access", "alerts", "connections", "hosting", "modules", "server")
TOP = ("search", "batch", "guide")

ROOT = Path(__file__).resolve().parent.parent.parent
SKILL_FILE = "SKILL.md"
MAX_SKILL = 20_000
GUIDES = ROOT / "skills"


def is_service(spec: ToolSpec) -> bool:
    """A tool of a connected service: GitHub, RunPod, Notion, Google and the like."""
    return spec.integration is not None and (spec.group == spec.integration or spec.group in SERVERS)


def layer(spec: ToolSpec) -> str:
    """base, service or module."""
    if spec.name in TOP or spec.group in BASE:
        return "base"
    return "service" if is_service(spec) else "module"


def tools_by_domain(specs: list[ToolSpec], kind: str) -> dict[str, list[ToolSpec]]:
    """The tools of one layer by domain, in name order."""
    domains: dict[str, list[ToolSpec]] = {}
    for spec in sorted(specs, key=lambda spec: spec.name):
        if layer(spec) == kind:
            domains.setdefault(spec.group, []).append(spec)
    return domains


# sounds complicated for "which module is this". its because the tool is called store.something, but the module
# behind it is points.store. so try the exact name -> then the parent -> then whatever most of the tools belong to.
def find_module(name: str, specs: list[ToolSpec]) -> str:
    """The module of a module domain, such as points or points.store for store.

    The module or sub-module named like the domain, else the parent module named like it, else the module most
    of its tools belong to, else the domain name.
    """
    modules = [spec.module for spec in specs if spec.module]
    if not modules:
        return name
    for module in modules:
        if module == name or module.endswith(f".{name}"):
            return module
    if any(module.partition(".")[0] == name for module in modules):
        return name
    return Counter(modules).most_common(1)[0][0]


def module_folder(name: str, specs: list[ToolSpec]) -> Path:
    """The folder of a module domain."""
    return manifest.get_folder(find_module(name, specs))


def read_skill(name: str, specs: list[ToolSpec]) -> str | None:
    """The SKILL.md of a module domain, or None."""
    path = module_folder(name, specs) / SKILL_FILE
    return path.read_text()[:MAX_SKILL] if path.is_file() else None


def _parse_frontmatter(text: str) -> dict:
    """The YAML frontmatter of a SKILL.md, or {}."""
    if not text.startswith("---\n"):
        return {}
    head = text[4:].split("\n---", 1)[0]
    try:
        frontmatter = yaml.safe_load(head)
    except yaml.YAMLError:
        return {}
    return frontmatter if isinstance(frontmatter, dict) else {}


def list_guides() -> list[dict]:
    """The skills in skills/: name and description, in name order."""
    guides = []
    for path in sorted(GUIDES.glob(f"*/{SKILL_FILE}")):
        frontmatter = _parse_frontmatter(path.read_text())
        guides.append({"name": path.parent.name, "description": str(frontmatter.get("description", ""))})
    return guides


# name comes from outside and we use it in a path. so only names that we listed ourselves.
def read_guide(name: str) -> str | None:
    """The text of one skill in skills/, or None."""
    if name not in {guide["name"] for guide in list_guides()}:
        return None
    return (GUIDES / name / SKILL_FILE).read_text()[:MAX_SKILL]
