"""Checks that a pod image is godfather-base at a minimum version, from its registry labels. No Flask here.

resolve() reads the image from its registry with the OCI distribution API and an anonymous token, so
the image must be public. An image built FROM godfather-base keeps the version label and passes.
"""

# godfather needs a few programs inside the image (the login script for example). without them the pod starts, costs
# money, and nobody can get in. so read the label from the registry BEFORE we create anything.

import dataclasses
import re

import requests

from core import net
from core.cache import cache
from core.errors import ServiceError

# The label godfather-base sets from its VERSION file; part of the pod image contract.
VERSION_LABEL = "com.ais-asu.godfather.base-version"
DOCKER_HUB = "registry-1.docker.io"
TIMEOUT = 10
CACHE_SECONDS = 600
MANIFEST_TYPES = ", ".join(
    [
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    ]
)
INDEX_TYPES = (
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
)
VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
REFERENCE_RE = re.compile(r"^[a-z0-9]+([._/-][a-z0-9]+)*$")


class ImageError(ServiceError):
    def __init__(self, message: str):
        super().__init__(message, 422)


@dataclasses.dataclass(frozen=True)
class Reference:
    registry: str
    repository: str
    tag: str
    digest: str | None

    # a tag can move, :latest today is not :latest tomorrow. a digest cant, its the hash of the content. so check it
    # once and start exactly that one.
    def pinned(self, digest: str) -> str:
        """The reference by digest, which RunPod pulls as is."""
        host = "" if self.registry == DOCKER_HUB else f"{self.registry}/"
        return f"{host}{self.repository}@{digest}"


@dataclasses.dataclass(frozen=True)
class ImageInfo:
    reference: str
    digest: str
    version: str | None


# "python" is really registry-1.docker.io/library/python:latest. docker fills in all of that quietly, so we have to
# do the same.
def parse(reference: str) -> Reference:
    """Split registry, repository, tag and digest. Docker Hub names get registry-1.docker.io and library/."""
    name, _, digest_part = reference.partition("@")
    digest = digest_part or None
    tag = "latest"
    last = name.rsplit("/", 1)[-1]
    if ":" in last:
        name, tag = name.rsplit(":", 1)
    first, _, rest = name.partition("/")
    if rest and ("." in first or ":" in first or first == "localhost"):
        registry, repository = first, rest
    else:
        registry, repository = DOCKER_HUB, name
    if registry == DOCKER_HUB and "/" not in repository:
        repository = f"library/{repository}"
    if registry == "docker.io":
        registry = DOCKER_HUB
    if not REFERENCE_RE.match(repository) or not tag or (digest is not None and not digest.startswith("sha256:")):
        raise ImageError(f"{reference} is not an image reference")
    return Reference(registry, repository, tag, digest)


def version_tuple(version: str | None) -> tuple[int, int, int] | None:
    match = VERSION_RE.match(version or "")
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def is_current(version: str | None, minimum: str) -> bool:
    """True when version is at or above minimum. An empty minimum turns the check off."""
    if not minimum:
        return True
    have, need = version_tuple(version), version_tuple(minimum)
    return have is not None and need is not None and have >= need


# registries want a token even for public images, but they only tell you where to get it after you failed once. so:
# ask -> 401 -> get the token -> ask again. and keep the token for the next request.
class Registry:
    """Requests to the registry of one image, with an anonymous pull token when it asks for one."""

    def __init__(self, reference: Reference):
        self.reference = reference
        self.base_url = f"https://{reference.registry}/v2/{reference.repository}"
        self.token: str | None = None

    def fetch_manifest(self, version: str) -> requests.Response:
        """The manifest of a tag or a digest. The caller checks the status."""
        return self._get(f"{self.base_url}/manifests/{version}", MANIFEST_TYPES)

    def fetch_config(self, digest: str) -> dict:
        """The image config. Registries answer with a redirect to storage, which is followed once to a public host."""
        response = self._get(f"{self.base_url}/blobs/{digest}", "application/json")
        if response.status_code in (301, 302, 307, 308) and response.headers.get("Location"):
            response = net.get(response.headers["Location"], timeout=TIMEOUT, allow_redirects=False)
        if response.status_code != 200:
            raise ImageError(f"The registry answered {response.status_code} for the image config")
        return response.json()

    def _get(self, url: str, accept: str) -> requests.Response:
        response = self._send(url, accept)
        if response.status_code == 401 and self.token is None:
            self.token = self._fetch_token(response)
            if self.token:
                response = self._send(url, accept)
        return response

    def _send(self, url: str, accept: str) -> requests.Response:
        headers = {"Accept": accept}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return net.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=False)

    def _fetch_token(self, refusal: requests.Response) -> str | None:
        """An anonymous pull token from the Bearer challenge of a 401."""
        challenge = refusal.headers.get("WWW-Authenticate", "")
        if not challenge.lower().startswith("bearer "):
            return None
        params = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
        if "realm" not in params:
            return None
        query = {"service": params.get("service", ""), "scope": f"repository:{self.reference.repository}:pull"}
        response = net.get(params["realm"], params=query, timeout=TIMEOUT, allow_redirects=False)
        if response.status_code != 200:
            return None
        body = response.json()
        return body.get("token") or body.get("access_token")


def _fetch(reference: Reference) -> ImageInfo:
    registry = Registry(reference)
    response = registry.fetch_manifest(reference.digest or reference.tag)
    if response.status_code in (401, 403, 404):
        raise ImageError(
            f"{reference.repository}:{reference.tag} was not found, or the image is private. Make it public."
        )
    if response.status_code != 200:
        raise ImageError(f"The registry answered {response.status_code} for {reference.repository}")
    digest = response.headers.get("Docker-Content-Digest") or reference.digest
    manifest = response.json()
    # one tag can hold several builds (intel, arm...), then we get a list first and not the image. so pick
    # linux/amd64 and ask once more.
    if manifest.get("mediaType") in INDEX_TYPES or "manifests" in manifest:
        build = _find_linux_amd64(manifest.get("manifests", []))
        if build is None:
            raise ImageError(f"{reference.repository} has no linux/amd64 image")
        response = registry.fetch_manifest(build["digest"])
        if response.status_code != 200:
            raise ImageError(f"The registry answered {response.status_code} for the linux/amd64 image")
        manifest = response.json()
    config_digest = (manifest.get("config") or {}).get("digest")
    if not digest or not config_digest:
        raise ImageError(f"The registry gave no digest for {reference.repository}")
    labels = (registry.fetch_config(config_digest).get("config") or {}).get("Labels") or {}
    return ImageInfo(reference.pinned(digest), digest, labels.get(VERSION_LABEL))


def _find_linux_amd64(builds: list[dict]) -> dict | None:
    for build in builds:
        platform = build.get("platform") or {}
        if platform.get("os") == "linux" and platform.get("architecture") == "amd64":
            return build
    return None


def resolve(reference: str) -> ImageInfo:
    """The digest and godfather-base version of an image. Raises ImageError. Results are cached for 10 minutes."""
    parsed = parse(reference.strip())

    def fetch() -> ImageInfo:
        try:
            return _fetch(parsed)
        except (requests.RequestException, ValueError) as error:
            raise ImageError(f"Could not read {parsed.repository} from {parsed.registry}") from error

    return cache.get_or_compute(("godfather.image", reference.strip()), CACHE_SECONDS, fetch)


def check(info: ImageInfo, minimum: str) -> None:
    """Raise ImageError unless the image is godfather-base at or above minimum."""
    if not minimum:
        return
    if info.version is None:
        raise ImageError(f"The image has no {VERSION_LABEL} label. Build it FROM godfather-base {minimum} or later.")
    if not is_current(info.version, minimum):
        raise ImageError(f"The image is godfather-base {info.version}. Godfather needs {minimum} or later.")
