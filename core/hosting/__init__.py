"""Hosting providers: the clouds an org runs Godfather pods and apps on. No Flask here.

A provider gives an org a client for its own account, tells whether the org configured it, and reads the
provider's pod shape: status, hardware, SSH address and public URL of a port. Modules store the provider
name with each pod and app and call get() with it. A module in PROVIDER_MODULES calls register() when it
is imported. The providers are RunPod (core/hosting/runpod.py), on the org's own account, and This server
(core/hosting/server.py), capped containers on the deployment's server.
"""

# an app has to run somewhere, runpod or our own server. they are nothing alike, but the hosting module shouldnt
# care. so there is one list of questions every provider has to answer (start it, is it healthy, whats the url), and
# the rest of the code only asks those.

import importlib
from typing import Any, Protocol

from core.errors import ServiceError

DEFAULT = "runpod"


class HostingError(RuntimeError):
    """A provider refused or failed a request. status is the provider's HTTP status, or None."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.message = message
        self.status = status


class ProviderError(ServiceError):
    """The provider name is unknown, or the org has not configured the provider."""


class HostingClient(Protocol):
    """The calls Godfather and hosting make on an org's provider account. The pod dicts are the provider's own."""

    def list_pods(self) -> list[dict]: ...

    def get_pod(self, pod_id: str) -> dict | None: ...

    def create_pod(self, body: dict) -> dict: ...

    def update_pod(self, pod_id: str, body: dict) -> Any: ...

    def start_pod(self, pod_id: str) -> Any: ...

    def stop_pod(self, pod_id: str) -> Any: ...

    def restart_pod(self, pod_id: str) -> Any: ...

    def delete_pod(self, pod_id: str) -> Any: ...


# Protocol = duck typing that the type checker understands. no base class needed, if it has these methods, it is
# one.
class HostingProvider(Protocol):
    """One hosting provider. name is the key stored with pods and apps."""

    name: str
    title: str
    # The key in core.integrations.registry where an org saves its keys for this provider, or "" for none
    integration: str
    # Whether Godfather can run member pods here: they need an SSH address
    godfather: bool

    def configured(self, db, org_id: int | None) -> bool:
        """Whether the org saved the keys this provider needs. org_id None is the deployment, for shared apps."""

    def client(self, db, org_id: int | None) -> HostingClient:
        """A client for the org's account. Raises ProviderError with status 400 when the org has no keys."""

    def status(self, pod: dict | None) -> str:
        """RUNNING, EXITED, GONE (pod is None), UNKNOWN, or another upper-case state of the provider."""

    def pod_name(self, pod: dict) -> str | None:
        """The name the pod was created with: the name field of the create body."""

    def machine(self, pod: dict | None) -> dict | None:
        """The pod's hardware and location, or None."""

    def ssh_address(self, pod: dict) -> tuple[str, int] | None:
        """(host, port) of a running pod's SSH port, or None when it has none yet."""

    def proxy_url(self, pod_id: str, port: int, path: str) -> str:
        """The address of an http port of a pod that Platform can reach. Raises HostingError when there is none."""

    def healthy(self, pod_id: str, port: int, path: str | None) -> bool:
        """Whether the pod answers path on port with a status below 400. path None checks that the port accepts a
        connection."""

    def validate(self, manifest: dict) -> None:
        """Raise HostingError when the app manifest has fields this provider cannot run, or lacks one it needs."""

    def request(
        self,
        app_name: str,
        org_prefix: str | None,
        pod_id: str | None,
        manifest: dict,
        image: str,
        env: dict,
        client: HostingClient | None,
    ) -> tuple[str, str, dict]:
        """The call a deploy makes, as (method, path, body): create the pod, or change the one in pod_id.

        client is the org's client, for a provider that reads its catalog to fill the body. None in a dry run
        without keys. Raises HostingError when the body needs the client and it is None.
        """


PROVIDERS: dict[str, HostingProvider] = {}
# Importing these registers their providers
PROVIDER_MODULES = ["core.hosting.runpod", "core.hosting.server"]


def register(provider: HostingProvider) -> None:
    PROVIDERS[provider.name] = provider


def load() -> None:
    """Import every provider module, so each provider and its integration are registered."""
    for name in PROVIDER_MODULES:
        importlib.import_module(name)


def get(name: object) -> HostingProvider:
    """The provider with this name. Raises ProviderError with status 400 for an unknown name."""
    load()
    provider = PROVIDERS.get(name) if isinstance(name, str) else None
    if provider is None:
        known = ", ".join(sorted(PROVIDERS)) or "none"
        raise ProviderError(f"provider must be one of: {known}")
    return provider


# A pod in this state is gone for good and is never adopted
TERMINATED = "TERMINATED"


# create can time out on our side and still work on theirs. if we just try again we pay for two pods. so first look
# for one with the name we were about to use, and adopt it.
def find_by_name(
    provider: HostingProvider, client: HostingClient, name: str, held: set[str] | frozenset[str] = frozenset()
) -> dict | None:
    """The newest pod on the account that has this name, is not terminated and has no id in held, or None.

    A create that timed out or failed with a 5xx may have made the pod anyway. The caller adopts the pod
    this returns, so a retry does not make a second one.
    """
    found = [
        pod
        for pod in client.list_pods()
        if provider.pod_name(pod) == name
        and str(pod.get("id")) not in held
        and provider.status(pod) not in (TERMINATED, "GONE")
    ]
    found.sort(key=lambda pod: str(pod.get("createdAt") or pod.get("started_at") or ""))
    return found[-1] if found else None


def retryable(error: HostingError) -> bool:
    """Whether a failed create may have made the pod: no answer, or a 5xx answer."""
    return error.status is None or error.status >= 500


def listing(db, org_id: int) -> list[dict]:
    """Each provider with its title, its integration key and whether the org configured it."""
    load()
    return [
        {
            "name": provider.name,
            "title": provider.title,
            "integration": provider.integration,
            "configured": provider.configured(db, org_id),
        }
        for provider in sorted(PROVIDERS.values(), key=lambda provider: provider.title.lower())
    ]
