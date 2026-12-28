"""Pods on an org's RunPod account: officers manage them, members connect with short-lived certificates."""

import datetime
import functools
from types import TracebackType

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.serialization import SSHCertificate, load_ssh_public_identity

from tests.contract import runpod_v2
from tests.contract.conftest import MEMBER_DISCORD_ID


class FakeRunPod:
    """The org's RunPod account. Create bodies must match the v2 spec; pods are the spec's example pod."""

    def __init__(self):
        self.pods: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.made = 0

    def create_pod(self, body):
        runpod_v2.check(body, "CreatePodRequest")
        self.made += 1
        pod_id = f"pod{self.made}"
        self.calls.append(("create", body))
        self.pods[pod_id] = runpod_v2.pod(
            id=pod_id,
            name=body["name"],
            status="RUNNING",
            cost=0.2,
            dataCenterId="US-TX-3",
            gpu={"id": "NVIDIA A40", "count": 1, "vcpuCount": 9, "memory": 50},
            ssh={"proxy": None, "direct": None},
            runtime={"ports": [{"ip": "203.0.113.5", "private": 22, "public": 40022, "type": "tcp"}]},
        )
        return self.pods[pod_id]

    def list_pods(self):
        return list(self.pods.values())

    def get_pod(self, pod_id):
        return self.pods.get(pod_id)

    def gpu_types(self, cloud):
        self.calls.append(("gpu_types", cloud))
        return [
            {
                "id": "NVIDIA RTX A4000",
                "name": "RTX A4000",
                "memory": 16,
                "community": True,
                "secure": True,
                "manufacturer": "NVIDIA",
                "availability": "NONE",
                "price": {"community": 0.17, "secure": 0.25},
            },
            {
                "id": "NVIDIA RTX A6000",
                "name": "RTX A6000",
                "memory": 48,
                "community": True,
                "secure": True,
                "manufacturer": "NVIDIA",
                "availability": "LOW",
                "price": {"community": 0.33, "secure": 0.59},
            },
            {
                "id": "NVIDIA RTX A4500",
                "name": "RTX A4500",
                "memory": 20,
                "community": True,
                "secure": True,
                "manufacturer": "NVIDIA",
                "availability": "LOW",
                "price": {"community": 0.19, "secure": 0.25},
            },
            {
                "id": "NVIDIA L4",
                "name": "L4",
                "memory": 24,
                "community": False,
                "secure": True,
                "manufacturer": "NVIDIA",
                "availability": "HIGH",
                "price": {"community": 0.44, "secure": 0.59},
            },
            {"id": "unknown", "name": "unknown", "community": True, "secure": True, "manufacturer": "UNKNOWN"},
        ]

    def start_pod(self, pod_id):
        self.calls.append(("start", pod_id))
        self.pods[pod_id]["status"] = "RUNNING"

    def stop_pod(self, pod_id):
        self.calls.append(("stop", pod_id))
        self.pods[pod_id]["status"] = "EXITED"

    def restart_pod(self, pod_id):
        self.calls.append(("restart", pod_id))
        self.pods[pod_id]["status"] = "RUNNING"

    def delete_pod(self, pod_id):
        from core.hosting.runpod import RunPodError

        self.calls.append(("delete", pod_id))
        if pod_id not in self.pods:
            raise RunPodError("RunPod answered 404: pod not found", 404)
        self.pods.pop(pod_id)


@pytest.fixture
def runpod(app, monkeypatch):
    from core.db import db_connect
    from modules.godfather import base
    from modules.godfather.models import ComputeCliCode, ComputeConnection, ComputeKey, ComputePod, ComputeSession

    monkeypatch.setenv("SECRETS_KEY", Fernet.generate_key().decode())
    fake = FakeRunPod()
    monkeypatch.setattr(base, "get_client", lambda db, org_id, provider="runpod": fake)
    yield fake
    db = db_connect.SessionLocal()
    db.query(ComputeSession).delete()
    db.query(ComputeConnection).delete()
    db.query(ComputePod).delete()
    db.query(ComputeKey).delete()
    db.query(ComputeCliCode).delete()
    db.commit()
    db.close()


def _user_key():
    from modules.godfather import ssh

    return ssh.generate_keypair("alice@laptop")[0]


def _create(client, headers, **body):
    return client.post("/api/compute/soda/pods", json={"name": "workshop", **body}, headers=headers)


def test_officer_creates_and_lists_a_pod(client, officer_headers, runpod):
    response = _create(client, officer_headers, gpu_type_id="NVIDIA A40", env={"HF_HOME": "/workspace/hf"})
    assert response.status_code == 201
    assert response.get_json()["pod"]["status"] == "RUNNING"
    _, body = runpod.calls[0]
    assert body["gpu"] == {"id": "NVIDIA A40", "count": 1} and body["cloud"] == "COMMUNITY"
    assert body["image"].startswith("ghcr.io/theaisocietyasu/godfather-base@sha256:") and body["ports"] == ["22/tcp"]
    assert body["disk"] == 20 and "mounts" not in body
    assert body["env"]["HF_HOME"] == "/workspace/hf"
    assert body["env"]["GODFATHER_SSH_CA_PUBLIC_KEY"].startswith("ssh-ed25519 ")
    assert "PRIVATE" not in str(body)

    pods = client.get("/api/compute/soda/pods", headers=officer_headers).get_json()["pods"]
    assert [(pod["id"], pod["name"], pod["status"]) for pod in pods] == [("pod1", "workshop", "RUNNING")]


def test_cpu_pods_and_bad_requests(client, officer_headers, runpod):
    assert _create(client, officer_headers, use_cpu_only=True).status_code == 201
    _, body = runpod.calls[0]
    assert body["cpu"] == {"id": "cpu3c", "vcpuCount": 2} and "gpu" not in body and "mounts" not in body
    assert _create(client, officer_headers, volume_in_gb=50, volume_mount_path="/data").status_code == 201
    assert runpod.calls[1][1]["mounts"] == {"persistent": {"size": 50, "path": "/data"}}
    for bad in (
        {"env": {"GODFATHER_SETUP": "false"}},
        {"volume_in_gb": -1},
        {"volume_in_gb": 5},
        {"use_cpu_only": True, "vcpu_count": 3},
        {"cloud_type": "MOON"},
        {"allowed_users": ["not-an-id"]},
    ):
        assert _create(client, officer_headers, **bad).status_code == 400


def test_member_sees_and_connects_to_shared_running_pods(client, member_client, officer_headers, runpod, monkeypatch):
    from modules.godfather import api

    monkeypatch.setattr(api, "_is_officer", lambda org, discord_id: False)
    _create(client, officer_headers)
    assert member_client.get("/api/compute/soda/me/pods").get_json() == {"pods": []}
    key = _user_key()
    denied = member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": key})
    assert denied.status_code == 403

    shared = client.put(
        "/api/compute/soda/pods/pod1", json={"allowed_users": [MEMBER_DISCORD_ID]}, headers=officer_headers
    )
    assert shared.get_json()["pod"]["allowed_users"] == [MEMBER_DISCORD_ID]
    assert [pod["id"] for pod in member_client.get("/api/compute/soda/me/pods").get_json()["pods"]] == ["pod1"]

    info = member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": key}).get_json()["ssh_info"]
    assert (info["host"], info["port"], info["username"], info["is_admin"]) == ("203.0.113.5", 40022, "root", False)
    cert = load_ssh_public_identity(info["certificate"].encode())
    assert isinstance(cert, SSHCertificate)
    assert cert.valid_principals == [b"gf-pod1"]
    assert cert.critical_options[b"force-command"].startswith(b"/usr/local/bin/godfather-login ")
    assert member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": "nope"}).status_code == 400

    client.post("/api/compute/soda/pods/pod1/action", json={"action": "stop"}, headers=officer_headers)
    assert member_client.get("/api/compute/soda/me/pods").get_json() == {"pods": []}
    stopped = member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": key})
    assert stopped.status_code == 409


def test_member_page_lists_the_members_pods_sessions_and_connections(
    client, member_client, officer_headers, runpod, monkeypatch
):
    from modules.godfather import api

    monkeypatch.setattr(api, "_is_officer", lambda org, discord_id: False)
    _create(client, officer_headers, allowed_users=[MEMBER_DISCORD_ID])
    _create(client, officer_headers, name="private")
    client.post("/api/compute/soda/pods/pod1/action", json={"action": "stop"}, headers=officer_headers)
    assert client.get("/api/compute/soda/me").status_code == 401

    page = member_client.get("/api/compute/soda/me").get_json()
    assert page["organization"]["prefix"] == "soda"
    assert [(pod["id"], pod["status"], pod["image_current"]) for pod in page["pods"]] == [("pod1", "EXITED", True)]
    assert page["sessions"] == [] and page["connections"] == []
    assert page["cli"] == {"package": "godfather-cli", "install": "pip install godfather-cli"}

    client.post("/api/compute/soda/pods/pod1/action", json={"action": "start"}, headers=officer_headers)
    member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": _user_key()})
    connections = member_client.get("/api/compute/soda/me").get_json()["connections"]
    assert [(connection["pod_id"], connection["is_admin"]) for connection in connections] == [("pod1", False)]


def test_gpu_types_list_stock_for_the_chosen_cloud(client, officer_headers, runpod):
    answer = client.get("/api/compute/soda/gpu-types?cloud=COMMUNITY", headers=officer_headers)
    gpus = answer.get_json()["gpu_types"]
    assert [(gpu["id"], gpu["availability"], gpu["price"]) for gpu in gpus] == [
        ("NVIDIA RTX A4500", "LOW", 0.19),
        ("NVIDIA RTX A6000", "LOW", 0.33),
        ("NVIDIA RTX A4000", "NONE", 0.17),
    ]
    secure = client.get("/api/compute/soda/gpu-types?cloud=secure", headers=officer_headers).get_json()
    assert secure["gpu_types"][0]["id"] == "NVIDIA L4"
    client.get("/api/compute/soda/gpu-types?cloud=COMMUNITY", headers=officer_headers)
    assert [call for call in runpod.calls if call[0] == "gpu_types"] == [
        ("gpu_types", "COMMUNITY"),
        ("gpu_types", "SECURE"),
    ]
    assert client.get("/api/compute/soda/gpu-types?cloud=MOON", headers=officer_headers).status_code == 400
    assert client.get("/api/compute/soda/gpu-types").status_code == 401


def _cert(info):
    cert = load_ssh_public_identity(info["ssh_info"]["certificate"].encode())
    assert isinstance(cert, SSHCertificate)
    return cert


def test_officers_get_a_member_certificate_by_default(client, member_client, officer_headers, runpod):
    _create(client, officer_headers)
    info = member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": _user_key()}).get_json()
    cert = _cert(info)
    assert info["ssh_info"]["is_admin"] is False
    assert list(cert.critical_options) == [b"force-command"]
    assert set(cert.extensions) == {b"permit-pty", b"permit-port-forwarding"}
    assert cert.valid_before - cert.valid_after == (12 * 60 + 5) * 60


def test_root_needs_admin_an_officer_and_pod_admin(client, member_client, officer_headers, runpod, monkeypatch):
    from core import events
    from modules.godfather import api

    sent = []
    monkeypatch.setattr(events, "emit", lambda org, event, message: sent.append(event))
    _create(client, officer_headers)
    url = "/api/compute/soda/me/pods/pod1/connect"
    body = {"public_key": _user_key(), "admin": True}
    refused = member_client.post(url, json=body)
    assert refused.status_code == 403 and "pod admin" in refused.get_json()["error"]

    turned_on = client.put("/api/compute/soda/pods/pod1/admin", json={"enabled": True}, headers=officer_headers)
    assert turned_on.status_code == 200 and turned_on.get_json()["pod"]["admin_enabled"] is True
    info = member_client.post(url, json=body).get_json()
    cert = _cert(info)
    assert info["ssh_info"]["is_admin"] is True and cert.critical_options == {}
    assert b"permit-agent-forwarding" in cert.extensions and cert.key_id.endswith(b":admin")
    assert cert.valid_before - cert.valid_after == 65 * 60
    assert sent == ["pod.root_access"]

    monkeypatch.setattr(api, "_is_officer", lambda org, discord_id: False)
    assert member_client.post(url, json=body).status_code == 403


def test_only_the_owner_changes_pod_admin(client, officer_headers, runpod):
    from core.db import db_connect
    from modules.godfather.models import ComputePod

    _create(client, officer_headers)
    db = db_connect.SessionLocal()
    db.query(ComputePod).update({"created_by": "someone-else"})
    db.commit()
    db.close()
    url = "/api/compute/soda/pods/pod1/admin"
    answer = client.put(url, json={"enabled": True}, headers=officer_headers)
    assert answer.status_code == 403 and "owner" in answer.get_json()["error"]
    assert client.put(url, json={"enabled": "yes"}, headers=officer_headers).status_code == 400


def test_actions_and_terminate(client, officer_headers, runpod):
    _create(client, officer_headers)
    for action in ("stop", "start", "restart"):
        assert (
            client.post(
                "/api/compute/soda/pods/pod1/action", json={"action": action}, headers=officer_headers
            ).status_code
            == 200
        )
    assert runpod.calls[1:] == [("stop", "pod1"), ("start", "pod1"), ("stop", "pod1"), ("start", "pod1")]
    assert (
        client.post(
            "/api/compute/soda/pods/pod1/action", json={"action": "explode"}, headers=officer_headers
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/compute/soda/pods/pod1/action", json={"action": "terminate"}, headers=officer_headers
        ).status_code
        == 200
    )
    assert client.get("/api/compute/soda/pods", headers=officer_headers).get_json() == {"pods": []}
    assert client.get("/api/compute/soda/pods/pod1", headers=officer_headers).status_code == 404


def test_terminate_forgets_a_pod_already_deleted_on_runpod(client, officer_headers, runpod):
    _create(client, officer_headers)
    runpod.pods.clear()
    gone = client.post("/api/compute/soda/pods/pod1/action", json={"action": "terminate"}, headers=officer_headers)
    assert gone.status_code == 200
    assert client.get("/api/compute/soda/pods", headers=officer_headers).get_json() == {"pods": []}


def test_keys_are_stored_encrypted_and_reused(client, officer_headers, runpod):
    from core.db import db_connect
    from modules.godfather.models import ComputeKey

    _create(client, officer_headers)
    _create(client, officer_headers, name="second")
    first_ca = runpod.calls[0][1]["env"]["GODFATHER_SSH_CA_PUBLIC_KEY"]
    assert runpod.calls[1][1]["env"]["GODFATHER_SSH_CA_PUBLIC_KEY"] == first_ca
    db = db_connect.SessionLocal()
    rows = db.query(ComputeKey).all()
    db.close()
    assert sorted(row.kind for row in rows) == ["backend", "user_ca"]
    assert all("PRIVATE KEY" not in row.private_key for row in rows)


def test_without_a_runpod_key_the_org_is_told(client, officer_headers, app, monkeypatch):
    monkeypatch.setenv("SECRETS_KEY", Fernet.generate_key().decode())
    response = _create(client, officer_headers)
    assert response.status_code == 400 and "runpod_api_key" in response.get_json()["error"]


def test_turning_godfather_off_hides_the_routes(client, officer_headers, runpod, restore_soda_config):
    orgs = client.get("/api/organizations/", headers=officer_headers).get_json()
    soda_id = next(org["id"] for org in orgs if org["prefix"] == "soda")
    client.put(f"/api/organizations/{soda_id}/modules", json={"modules": {"godfather": False}}, headers=officer_headers)
    assert client.get("/api/compute/soda/pods", headers=officer_headers).status_code == 404


class FakeSFTP:
    """An in-memory filesystem with the paramiko SFTPClient calls PodFiles uses."""

    def __init__(self):
        self.files: dict[str, bytes] = {"/workspace/train.py": b"print('hi')\n"}
        self.dirs: set[str] = {"/", "/workspace", "/workspace/data"}

    def _attr(self, name, path):
        import stat
        from types import SimpleNamespace

        is_dir = path in self.dirs
        mode = (stat.S_IFDIR | 0o755) if is_dir else (stat.S_IFREG | 0o644)
        size = 0 if is_dir else len(self.files[path])
        return SimpleNamespace(filename=name, st_mode=mode, st_size=size, st_mtime=1)

    def listdir_attr(self, path):
        if path not in self.dirs:
            raise FileNotFoundError(path)
        prefix = path.rstrip("/") + "/"
        names = {
            known[len(prefix) :] for known in [*self.files, *self.dirs] if known.startswith(prefix) and known != path
        }
        return [self._attr(name, prefix + name) for name in sorted(names) if "/" not in name]

    def stat(self, path):
        if path not in self.files and path not in self.dirs:
            raise FileNotFoundError(path)
        return self._attr(path.rsplit("/", 1)[-1], path)

    def open(self, path, mode):
        import io

        sftp = self
        if mode == "r":
            if path not in self.files:
                raise FileNotFoundError(path)
            return io.BytesIO(self.files[path])

        class Writer(io.BytesIO):
            def __exit__(
                self,
                exc_type: type[BaseException] | None,
                exc_val: BaseException | None,
                exc_tb: TracebackType | None,
            ) -> None:
                sftp.files[path] = self.getvalue()
                super().__exit__(exc_type, exc_val, exc_tb)

        return Writer()

    def getfo(self, path, buffer):
        buffer.write(self.files[path])

    def putfo(self, stream, path):
        self.files[path] = stream.read()

    def mkdir(self, path):
        if path in self.dirs:
            raise OSError("exists")
        self.dirs.add(path)

    def rename(self, old, new):
        self.files[new] = self.files.pop(old)

    def close(self):
        pass


class FakeSSH:
    def __init__(self):
        self.commands: list[str] = []

    def exec_command(self, command, timeout=None):
        from types import SimpleNamespace

        self.commands.append(command)
        stdout = SimpleNamespace(channel=SimpleNamespace(recv_exit_status=lambda: 0))
        return None, stdout, None

    def close(self):
        pass


@pytest.fixture
def pod_fs(runpod, monkeypatch):
    from modules.godfather import files

    sftp, ssh = FakeSFTP(), FakeSSH()
    opened: list[tuple] = []

    def fake_open(host, port, private_key):
        opened.append((host, port, private_key.startswith("-----BEGIN OPENSSH PRIVATE KEY-----")))
        return files.PodFiles(ssh, sftp)

    monkeypatch.setattr(files.PodFiles, "open", staticmethod(fake_open))
    yield sftp, ssh, opened


def test_officers_manage_files_on_a_running_pod(client, officer_headers, pod_fs):
    import io

    sftp, ssh, opened = pod_fs
    _create(client, officer_headers)
    base = "/api/compute/soda/pods/pod1/files"

    listing = client.get(base, headers=officer_headers).get_json()
    assert listing["path"] == "/workspace"
    assert [(file["name"], file["type"]) for file in listing["files"]] == [("data", "directory"), ("train.py", "file")]
    assert opened[0] == ("203.0.113.5", 40022, True)

    read = client.post(f"{base}/read", json={"path": "/workspace/../workspace/train.py"}, headers=officer_headers)
    assert read.get_json() == {"path": "/workspace/train.py", "content": "print('hi')\n"}
    client.post(f"{base}/write", json={"path": "/workspace/train.py", "content": "x = 1\n"}, headers=officer_headers)
    assert sftp.files["/workspace/train.py"] == b"x = 1\n"

    download = client.post(f"{base}/download", json={"path": "/workspace/train.py"}, headers=officer_headers)
    assert download.status_code == 200 and download.data == b"x = 1\n"
    assert "train.py" in download.headers["Content-Disposition"]

    uploaded = client.post(
        f"{base}/upload",
        data={"path": "/workspace/data", "file": (io.BytesIO(b"a,b\n"), "rows.csv")},
        headers=officer_headers,
        content_type="multipart/form-data",
    )
    assert uploaded.get_json() == {"path": "/workspace/data/rows.csv"}
    assert sftp.files["/workspace/data/rows.csv"] == b"a,b\n"

    assert client.post(f"{base}/mkdir", json={"path": "/workspace/out"}, headers=officer_headers).status_code == 200
    renamed = client.post(
        f"{base}/rename",
        json={"old_path": "/workspace/train.py", "new_path": "/workspace/main.py"},
        headers=officer_headers,
    )
    assert renamed.status_code == 200 and "/workspace/main.py" in sftp.files
    deleted = client.post(f"{base}/delete", json={"path": "/workspace/it's here"}, headers=officer_headers)
    assert deleted.status_code == 200 and ssh.commands == ["rm -rf -- '/workspace/it'\"'\"'s here'"]


def test_file_requests_are_checked(client, member_client, officer_headers, pod_fs, runpod):
    _create(client, officer_headers)
    base = "/api/compute/soda/pods/pod1/files"
    assert client.post(f"{base}/read", json={"path": "relative.txt"}, headers=officer_headers).status_code == 400
    assert client.post(f"{base}/read", json={"path": "/missing"}, headers=officer_headers).status_code == 404
    for path in ("/", "/workspace/", "/root/../root"):
        assert client.post(f"{base}/delete", json={"path": path}, headers=officer_headers).status_code == 400
    assert client.post(f"{base}/upload", data={}, headers=officer_headers).status_code == 400
    assert client.get("/api/compute/soda/pods/nope/files", headers=officer_headers).status_code == 404
    assert member_client.get(f"{base}").status_code in (401, 403)

    client.post("/api/compute/soda/pods/pod1/action", json={"action": "stop"}, headers=officer_headers)
    assert client.get(base, headers=officer_headers).status_code == 409


def test_sessions_start_and_stop_a_pod(client, officer_headers, runpod):
    import datetime

    from core.db import db_connect
    from modules.godfather import schedule

    _create(client, officer_headers)
    runpod.pods["pod1"]["status"] = "EXITED"
    base = "/api/compute/soda/pods/pod1/sessions"
    utc = datetime.datetime(2099, 10, 9, 0, 0)

    def at(minutes):
        return utc + datetime.timedelta(minutes=minutes)

    created = client.post(
        base,
        json={"title": "Intro to CUDA", "start_at": "2099-10-08T17:00:00-07:00", "stop_at": "2099-10-09T02:00:00Z"},
        headers=officer_headers,
    )
    assert created.status_code == 201
    assert created.get_json()["session"]["start_at"] == "2099-10-09T00:00:00+00:00"
    client.post(
        base, json={"start_at": "2099-10-09T01:30:00Z", "stop_at": "2099-10-09T03:00:00Z"}, headers=officer_headers
    )
    assert len(client.get(base, headers=officer_headers).get_json()["sessions"]) == 2

    db = db_connect.SessionLocal()
    run = lambda minutes: schedule.run(db, now=at(minutes), client_for=lambda db, org_id, provider: runpod)  # noqa: E731
    assert run(-30) == {"started": [], "stopped": [], "failed": []}
    assert run(-5)["started"] == ["pod1"]
    assert runpod.pods["pod1"]["status"] == "RUNNING"
    assert run(60) == {"started": [], "stopped": [], "failed": []}
    # The first session ends while the second still runs
    assert run(125) == {"started": [], "stopped": [], "failed": []}
    assert run(185)["stopped"] == ["pod1"]
    assert runpod.pods["pod1"]["status"] == "EXITED"
    assert run(200) == {"started": [], "stopped": [], "failed": []}
    db.close()


def test_a_running_pod_is_stopped_after_its_session_and_others_are_left_alone(client, officer_headers, runpod):
    import datetime

    from core.db import db_connect
    from modules.godfather import schedule

    _create(client, officer_headers)
    _create(client, officer_headers, name="no sessions")
    body = {"start_at": "2099-10-09T00:00:00Z", "stop_at": "2099-10-09T01:00:00Z"}
    client.post("/api/compute/soda/pods/pod1/sessions", json=body, headers=officer_headers)
    db = db_connect.SessionLocal()
    now = datetime.datetime(2099, 10, 9, 0, 0)
    run = lambda when: schedule.run(db, now=when, client_for=lambda db, org_id, provider: runpod)  # noqa: E731
    assert run(now)["started"] == []
    assert run(now + datetime.timedelta(hours=2))["stopped"] == ["pod1"]
    assert runpod.pods["pod2"]["status"] == "RUNNING"
    db.close()


@pytest.mark.parametrize(
    "body",
    [
        None,
        {"start_at": "2099-10-09T00:00:00Z"},
        {"start_at": "2099-10-09T00:00:00", "stop_at": "2099-10-09T01:00:00"},
        {"start_at": "2099-10-09T02:00:00Z", "stop_at": "2099-10-09T01:00:00Z"},
        {"start_at": "2099-10-09T00:00:00Z", "stop_at": "2099-10-10T01:00:00Z"},
        {"start_at": "2020-01-01T00:00:00Z", "stop_at": "2020-01-01T01:00:00Z"},
        {"start_at": "tomorrow", "stop_at": "later"},
    ],
)
def test_bad_sessions_are_refused(client, officer_headers, runpod, body):
    _create(client, officer_headers)
    assert client.post("/api/compute/soda/pods/pod1/sessions", json=body, headers=officer_headers).status_code == 400


def test_deleting_and_terminating_clear_sessions(client, officer_headers, runpod):
    from core.db import db_connect
    from modules.godfather.models import ComputeSession

    _create(client, officer_headers)
    base = "/api/compute/soda/pods/pod1/sessions"
    body = {"start_at": "2099-01-01T00:00:00Z", "stop_at": "2099-01-01T01:00:00Z"}
    first = client.post(base, json=body, headers=officer_headers).get_json()["session"]["id"]
    client.post(base, json=body, headers=officer_headers)
    assert client.delete(f"{base}/{first}", headers=officer_headers).status_code == 200
    assert client.delete(f"{base}/{first}", headers=officer_headers).status_code == 404
    assert len(client.get(base, headers=officer_headers).get_json()["sessions"]) == 1
    client.post("/api/compute/soda/pods/pod1/action", json={"action": "terminate"}, headers=officer_headers)
    db = db_connect.SessionLocal()
    assert db.query(ComputeSession).count() == 0
    db.close()


# Godfather CLI sign-in: Discord login in the browser, then a bearer token on the member routes.


def _cli_sign_in(client, monkeypatch, discord_id=MEMBER_DISCORD_ID):
    import re

    from core import sign_in

    monkeypatch.setenv("ACCOUNTS_BASE_URL", "https://platform.example")
    monkeypatch.setattr(sign_in, "discord_user_id", lambda *args, **kwargs: discord_id)
    start = client.get("/api/compute/soda/cli/login")
    assert start.status_code == 302 and "discord.com" in start.location
    assert "redirect_uri=https%3A%2F%2Fplatform.example%2Fapi%2Fcompute%2Fcli%2Fcallback" in start.location
    with client.session_transaction() as session:
        state = session["godfather_cli_login"]["state"]
    page = client.get(f"/api/compute/cli/callback?state={state}&code=abc")
    match = re.search(r"plat_[A-Za-z0-9_\-]+", page.get_data(as_text=True))
    return page, match.group(0) if match else None


def test_cli_token_works_on_member_routes(app, client, officer_headers, runpod, monkeypatch):
    from modules.godfather import api

    monkeypatch.setattr(api, "_is_officer", lambda org, discord_id: False)
    _create(client, officer_headers, allowed_users=[MEMBER_DISCORD_ID])
    page, token = _cli_sign_in(app.test_client(), monkeypatch)
    assert page.status_code == 200 and token and page.headers["Cache-Control"] == "no-store"

    bearer = {"Authorization": f"Bearer {token}"}
    assert [pod["id"] for pod in client.get("/api/compute/soda/me/pods", headers=bearer).get_json()["pods"]] == ["pod1"]
    info = client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": _user_key()}, headers=bearer)
    assert info.status_code == 200 and info.get_json()["ssh_info"]["is_admin"] is False

    _, newer = _cli_sign_in(app.test_client(), monkeypatch)
    assert client.get("/api/compute/soda/me/pods", headers=bearer).status_code == 401
    assert client.get("/api/compute/soda/me/pods", headers={"Authorization": f"Bearer {newer}"}).status_code == 200
    assert client.get("/api/compute/soda/me/pods", headers={"Authorization": "Bearer plat_nope"}).status_code == 401


def test_cli_token_follows_server_membership(app, client, officer_headers, runpod, monkeypatch):
    from modules.godfather import api

    _, token = _cli_sign_in(app.test_client(), monkeypatch)
    bearer = {"Authorization": f"Bearer {token}"}
    monkeypatch.setattr(api, "_is_member", lambda org, discord_id: False)
    assert client.get("/api/compute/soda/me/pods", headers=bearer).status_code == 403
    monkeypatch.setattr(api, "_is_member", lambda org, discord_id: None)
    assert client.get("/api/compute/soda/me/pods", headers=bearer).status_code == 503


def _loopback_sign_in(app, monkeypatch, verifier="v" * 43, discord_id=MEMBER_DISCORD_ID):
    from urllib.parse import parse_qs, urlparse

    from core import sign_in
    from modules.godfather import cli_login

    monkeypatch.setenv("ACCOUNTS_BASE_URL", "https://platform.example")
    monkeypatch.setattr(sign_in, "discord_user_id", lambda *args, **kwargs: discord_id)
    browser = app.test_client()
    query = (
        f"port=53682&state=cli-state-123&code_challenge={cli_login.challenge_for(verifier)}&code_challenge_method=S256"
    )
    assert browser.get(f"/api/compute/soda/cli/login?{query}").status_code == 302
    with browser.session_transaction() as session:
        state = session["godfather_cli_login"]["state"]
    back = browser.get(f"/api/compute/cli/callback?state={state}&code=abc")
    url = urlparse(back.location)
    return back, url, parse_qs(url.query).get("code", [""])[0]


def test_challenge_matches_rfc_7636_appendix_b():
    from modules.godfather import cli_login

    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert cli_login.challenge_for(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_loopback_sign_in_returns_a_code_the_cli_redeems_once(app, client, runpod, monkeypatch):
    back, url, code = _loopback_sign_in(app, monkeypatch)
    assert back.status_code == 302
    assert (url.scheme, url.hostname, url.port, url.path) == ("http", "127.0.0.1", 53682, "/callback")
    assert "state=cli-state-123" in url.query and code and "plat_" not in back.location

    body = {"code": code, "code_verifier": "v" * 43}
    first = client.post("/api/compute/soda/cli/token", json=body)
    assert first.status_code == 200 and first.headers["Cache-Control"] == "no-store"
    token = first.get_json()["token"]
    assert token.startswith("plat_") and first.get_json()["expires_days"] == 90
    assert client.get("/api/compute/soda/me/pods", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.post("/api/compute/soda/cli/token", json=body).status_code == 400


def test_cli_token_refuses_bad_codes(app, client, runpod, monkeypatch):
    import datetime

    from core.db import db_connect
    from modules.godfather.models import ComputeCliCode

    empty = client.post("/api/compute/soda/cli/token", json={})
    assert empty.status_code == 400 and "required" in empty.get_json()["error"]
    assert client.post("/api/compute/nope/cli/token", json={}).status_code == 404

    _, _, code = _loopback_sign_in(app, monkeypatch)
    assert client.post("/api/compute/soda/cli/token", json={"code": code, "code_verifier": "w" * 43}).status_code == 400
    # A wrong verifier uses up the code.
    assert client.post("/api/compute/soda/cli/token", json={"code": code, "code_verifier": "v" * 43}).status_code == 400

    _, _, code = _loopback_sign_in(app, monkeypatch)
    db = db_connect.SessionLocal()
    db.query(ComputeCliCode).update({"expires_at": datetime.datetime(2000, 1, 1)})
    db.commit()
    db.close()
    assert client.post("/api/compute/soda/cli/token", json={"code": code, "code_verifier": "v" * 43}).status_code == 400
    assert (
        client.post("/api/compute/soda/cli/token", json={"code": "made-up", "code_verifier": "v" * 43}).status_code
        == 400
    )


@pytest.mark.parametrize(
    "query",
    [
        "port=53682",
        "port=80&state=cli-state-123&code_challenge=" + "c" * 43 + "&code_challenge_method=S256",
        "port=53682&state=cli-state-123&code_challenge=" + "c" * 43 + "&code_challenge_method=plain",
        "port=53682&state=x&code_challenge=" + "c" * 43 + "&code_challenge_method=S256",
        "port=53682&state=cli-state-123&code_challenge=short&code_challenge_method=S256",
    ],
)
def test_partial_or_bad_loopback_parameters_are_refused(app, runpod, monkeypatch, query):
    monkeypatch.setenv("ACCOUNTS_BASE_URL", "https://platform.example")
    assert app.test_client().get(f"/api/compute/soda/cli/login?{query}").status_code == 400


def test_member_sessions_list_upcoming_sessions_of_pods_the_member_may_use(client, officer_headers, runpod):
    import datetime

    from core.db import db_connect
    from core.time import utcnow
    from modules.godfather import schedule
    from modules.godfather.models import ComputePod, ComputeSession

    _create(client, officer_headers, allowed_users=[MEMBER_DISCORD_ID])
    _create(client, officer_headers, name="private")
    db = db_connect.SessionLocal()
    org_id = db.query(ComputePod).filter_by(pod_id="pod1").one().organization_id
    now = utcnow()
    hour = datetime.timedelta(hours=1)
    db.add_all(
        [
            ComputeSession(
                organization_id=org_id, pod_id="pod1", title="later", start_at=now + 3 * hour, stop_at=now + 4 * hour
            ),
            ComputeSession(
                organization_id=org_id, pod_id="pod1", title="soon", start_at=now + hour, stop_at=now + 2 * hour
            ),
            ComputeSession(
                organization_id=org_id, pod_id="pod1", title="past", start_at=now - 3 * hour, stop_at=now - hour
            ),
            ComputeSession(
                organization_id=org_id, pod_id="pod1", title="done", start_at=now, stop_at=now + hour, finished=True
            ),
            ComputeSession(
                organization_id=org_id, pod_id="pod2", title="hidden", start_at=now + hour, stop_at=now + 2 * hour
            ),
        ]
    )
    db.commit()
    sessions = schedule.member_sessions(db, org_id, MEMBER_DISCORD_ID, now=now)
    db.close()
    assert [session["title"] for session in sessions] == ["soon", "later"]
    first = sessions[0]
    assert first["pod_id"] == "pod1" and first["pod_name"] == "workshop" and "created_by" not in first
    start = datetime.datetime.fromisoformat(first["start_at"])
    assert start - datetime.datetime.fromisoformat(first["pod_starts_at"]) == datetime.timedelta(minutes=10)


def test_member_sessions_route_takes_the_cli_token(app, client, officer_headers, runpod, monkeypatch):
    from modules.godfather import api

    monkeypatch.setattr(api, "_is_officer", lambda org, discord_id: False)
    _create(client, officer_headers, allowed_users=[MEMBER_DISCORD_ID])
    _, token = _cli_sign_in(app.test_client(), monkeypatch)
    answer = client.get("/api/compute/soda/me/sessions", headers={"Authorization": f"Bearer {token}"})
    assert answer.status_code == 200 and answer.get_json() == {"sessions": []}


def test_cli_sign_in_is_refused_when_it_should_be(app, runpod, monkeypatch):
    from modules.godfather import api

    monkeypatch.setattr(api, "_is_member", lambda org, discord_id: False)
    page, token = _cli_sign_in(app.test_client(), monkeypatch)
    assert page.status_code == 403 and token is None

    stray = app.test_client().get("/api/compute/cli/callback?state=forged&code=abc")
    assert stray.status_code == 400

    monkeypatch.delenv("ACCOUNTS_BASE_URL")
    assert app.test_client().get("/api/compute/soda/cli/login").status_code == 503


def test_cli_messages_and_pod_image_come_from_config(app, client, officer_headers, runpod, monkeypatch):
    from core.config import config

    expired = client.get("/api/compute/soda/me/pods", headers={"Authorization": "Bearer plat_nope"})
    assert expired.get_json()["error"] == "The CLI token is invalid or expired. Run godfather auth again."
    stray = app.test_client().get("/api/compute/cli/callback?state=forged&code=abc")
    assert "Run godfather auth again." in stray.get_data(as_text=True)

    monkeypatch.setattr(config, "GODFATHER_CLI_NAME", "gf")
    monkeypatch.setattr(config, "GODFATHER_POD_IMAGE", "example/pod:1")
    expired = client.get("/api/compute/soda/me/pods", headers={"Authorization": "Bearer plat_nope"})
    assert expired.get_json()["error"] == "The CLI token is invalid or expired. Run gf auth again."
    page, token = _cli_sign_in(app.test_client(), monkeypatch)
    assert token and "run gf auth and paste it" in page.get_data(as_text=True)

    assert _create(client, officer_headers).status_code == 201
    assert runpod.calls[0][1]["image"].startswith("example/pod@sha256:")
    assert set(runpod.calls[0][1]["env"]) >= {"GODFATHER_SSH_PUBLIC_KEY", "GODFATHER_SETUP"}


def test_runpod_refusal_reaches_the_dashboard(client, officer_headers, runpod, monkeypatch):
    from core.hosting.runpod import RunPodError

    def refuse(body):
        raise RunPodError("RunPod answered 422: cpu.vcpuCount is required", 422)

    monkeypatch.setattr(runpod, "create_pod", refuse)
    response = _create(client, officer_headers, use_cpu_only=True)
    assert response.status_code == 400
    assert "vcpuCount" in response.get_json()["error"]

    def fail(body):
        raise RunPodError("RunPod could not be reached")

    monkeypatch.setattr(runpod, "create_pod", fail)
    assert _create(client, officer_headers).status_code == 424


def test_pod_list_reads_v2_fields(client, officer_headers, runpod):
    assert _create(client, officer_headers).status_code == 201
    pod = client.get("/api/compute/soda/pods", headers=officer_headers).get_json()["pods"][0]
    assert pod["cost_per_hour"] == 0.2
    assert pod["machine"] == {"gpuTypeId": "NVIDIA A40", "dataCenterId": "US-TX-3"}


# Idempotent create: request_id and adopting a pod after a timeout


REQUEST_ID = "5f0c1b9e-3a2d-4c8e-9b71-2d6f0e8a4c13"


def _soda_id(db):
    from modules.organizations.models import Organization

    return db.query(Organization.id).filter_by(prefix="soda").scalar()


def test_the_same_request_id_twice_gives_one_pod(client, officer_headers, runpod):
    first = _create(client, officer_headers, request_id=REQUEST_ID)
    again = _create(client, officer_headers, request_id=REQUEST_ID.upper())
    assert (first.status_code, again.status_code) == (201, 201)
    assert first.get_json()["pod"]["id"] == again.get_json()["pod"]["id"] == "pod1"
    assert [call[0] for call in runpod.calls] == ["create"]
    pods = client.get("/api/compute/soda/pods", headers=officer_headers).get_json()["pods"]
    assert [pod["id"] for pod in pods] == ["pod1"]
    assert _create(client, officer_headers, request_id="not-a-uuid").status_code == 400


def test_two_creates_at_once_give_one_201_and_one_409(client, officer_headers, runpod):
    from core.db import db_connect
    from modules.godfather import service

    seen: list[object] = []
    create = runpod.create_pod

    def create_while_the_same_request_arrives(body):
        # The second call with the request_id arrives while the first one waits for RunPod
        db = db_connect.SessionLocal()
        try:
            listed = service.list_pods(db, _soda_id(db), runpod)
            seen.append([(pod["id"], pod["status"]) for pod in listed])
            service.create_pod(db, _soda_id(db), {"name": "workshop", "request_id": REQUEST_ID}, None, "img", runpod)
        except service.GodfatherError as error:
            seen.append(error.status)
        finally:
            db.close()
        return create(body)

    runpod.create_pod = create_while_the_same_request_arrives
    assert _create(client, officer_headers, request_id=REQUEST_ID).status_code == 201
    assert seen == [[(f"pending-{REQUEST_ID}", "PROVISIONING")], 409]
    assert [call[0] for call in runpod.calls] == ["create"]


def test_the_request_id_is_unique_for_each_org(app, runpod):
    from sqlalchemy.exc import IntegrityError

    from core.db import db_connect
    from modules.godfather.models import ComputePod

    with db_connect.SessionLocal() as db:
        org_id = _soda_id(db)
        db.add(ComputePod(organization_id=org_id, pod_id="a1", name="a", request_id=REQUEST_ID))
        db.add(ComputePod(organization_id=org_id, pod_id="b1", name="b", request_id=REQUEST_ID))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_a_create_that_times_out_adopts_the_pod_by_name(client, officer_headers, runpod):
    from core.hosting.runpod import RunPodError

    create = runpod.create_pod
    runpod.pods["old1"] = runpod_v2.pod(id="old1", name="workshop", status="TERMINATED")

    def made_then_timed_out(body):
        create(body)
        raise RunPodError("RunPod could not be reached")

    runpod.create_pod = made_then_timed_out
    response = _create(client, officer_headers, request_id=REQUEST_ID)
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["pod"]["id"] == "pod1"
    assert set(runpod.pods) == {"old1", "pod1"}
    pods = client.get("/api/compute/soda/pods", headers=officer_headers).get_json()["pods"]
    assert [(pod["id"], pod["status"]) for pod in pods] == [("pod1", "RUNNING")]


def test_a_refused_create_leaves_no_row_and_adopts_nothing(client, officer_headers, runpod):
    from core.hosting.runpod import RunPodError

    runpod.pods["podx"] = runpod_v2.pod(id="podx", name="workshop", status="RUNNING")

    def refuse(body):
        raise RunPodError("RunPod answered 400: no capacity", 400)

    runpod.create_pod = refuse
    assert _create(client, officer_headers, request_id=REQUEST_ID).status_code == 400
    assert client.get("/api/compute/soda/pods", headers=officer_headers).get_json()["pods"] == []
    runpod.create_pod = FakeRunPod.create_pod.__get__(runpod)
    assert _create(client, officer_headers, request_id=REQUEST_ID).status_code == 201


# Who is on a pod: access, recent connections and live sessions.


class FakeShell:
    """An SSH client that answers the presence script with fixed output."""

    def __init__(self, output: str, status: int = 0):
        self.output, self.status = output.encode(), status
        self.commands: list[str] = []

    def exec_command(self, command, timeout=None):
        from types import SimpleNamespace

        self.commands.append(command)
        channel = SimpleNamespace(recv_exit_status=lambda: self.status)
        return None, SimpleNamespace(read=lambda limit=-1: self.output, channel=channel), None

    def close(self):
        pass


@pytest.fixture
def names(monkeypatch):
    from modules.godfather import api

    known = {MEMBER_DISCORD_ID: "Alice A"}
    monkeypatch.setattr(api, "_name_lookup", lambda org: known.get)
    return known


def test_connections_are_recorded_and_listed(client, member_client, officer_headers, runpod, names, monkeypatch):
    from modules.godfather import api

    monkeypatch.setattr(api, "_is_officer", lambda org, discord_id: False)
    _create(client, officer_headers, allowed_users=[MEMBER_DISCORD_ID, "222222222222222222"])
    base = "/api/compute/soda/pods/pod1/members"
    empty = client.get(base, headers=officer_headers).get_json()
    assert empty["recent"] == [] and empty["access"]["is_public"] is False
    assert empty["access"]["allowed"] == [
        {"discord_id": "222222222222222222", "name": None},
        {"discord_id": MEMBER_DISCORD_ID, "name": "Alice A"},
    ]

    connected = member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": _user_key()})
    assert connected.status_code == 200
    recent = client.get(base, headers=officer_headers).get_json()["recent"]
    assert [(connection["discord_id"], connection["name"], connection["is_admin"]) for connection in recent] == [
        (MEMBER_DISCORD_ID, "Alice A", False)
    ]
    assert recent[0]["username"] == connected.get_json()["ssh_info"]["user_folder"] and recent[0]["created_at"]
    assert member_client.get(base).status_code in (401, 403)
    assert client.get("/api/compute/soda/pods/nope/members", headers=officer_headers).status_code == 404

    client.post("/api/compute/soda/pods/pod1/action", json={"action": "terminate"}, headers=officer_headers)
    from core.db import db_connect
    from modules.godfather.models import ComputeConnection

    db = db_connect.SessionLocal()
    assert db.query(ComputeConnection).count() == 0
    db.close()


def test_old_connections_are_deleted(client, officer_headers, runpod):
    import datetime

    from core.db import db_connect
    from core.time import utcnow
    from modules.godfather import connections
    from modules.godfather.models import ComputeConnection, ComputePod

    _create(client, officer_headers)
    db = db_connect.SessionLocal()
    org_id = db.query(ComputePod).one().organization_id
    old = utcnow() - datetime.timedelta(days=connections.CONNECTION_KEEP_DAYS + 1)
    db.add(ComputeConnection(organization_id=org_id, pod_id="pod1", discord_id="1", username="old", created_at=old))
    db.commit()
    connections.record_connection(db, org_id, "pod1", "2", "new", True)
    assert [connection.username for connection in db.query(ComputeConnection).all()] == ["new"]
    db.close()


def test_connected_now_reads_the_sessions_on_the_pod(
    client, member_client, officer_headers, runpod, names, monkeypatch
):
    from modules.godfather import api, files

    monkeypatch.setattr(api, "_is_officer", lambda org, discord_id: False)
    _create(client, officer_headers, is_public=True)
    folder = member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": _user_key()}).get_json()
    folder = folder["ssh_info"]["user_folder"]
    shell = FakeShell(
        f"member 340 {folder} -c cd '/workspace/users/{folder}' && exec bash\n"
        "admin 25 GODFATHER_USER=root-officer\n"
        "member x broken\n"
        "admin 9 GODFATHER_USER=\n"
    )
    opened: list[tuple] = []

    def fake_open(host, port, private_key, timeout):
        opened.append((host, port, timeout))
        return shell

    monkeypatch.setattr(files, "open_ssh", fake_open)
    body = client.get("/api/compute/soda/pods/pod1/members/connected", headers=officer_headers).get_json()
    assert opened == [("203.0.113.5", 40022, 5)]
    assert body["state"] == "known" and body["reason"] is None
    assert body["sessions"] == [
        {"username": folder, "is_admin": False, "seconds": 340, "discord_id": MEMBER_DISCORD_ID, "name": "Alice A"},
        {"username": "root-officer", "is_admin": True, "seconds": 25, "discord_id": None, "name": None},
    ]
    assert "godfather-login" in shell.commands[0] and "{" not in shell.commands[0].replace("${args#", "")


def test_connected_now_is_unknown_when_it_cannot_be_read(client, officer_headers, runpod, monkeypatch):
    from modules.godfather import files

    _create(client, officer_headers)
    url = "/api/compute/soda/pods/pod1/members/connected"

    def refuse(host, port, private_key, timeout):
        raise files.FilesError("Could not connect to the pod", 502)

    monkeypatch.setattr(files, "open_ssh", refuse)
    failed = client.get(url, headers=officer_headers)
    assert failed.status_code == 200
    assert failed.get_json() == {
        "pod_id": "pod1",
        "state": "unknown",
        "reason": "Could not connect to the pod",
        "sessions": [],
    }

    monkeypatch.setattr(files, "open_ssh", lambda *args: FakeShell("", status=3))
    other_image = client.get(url, headers=officer_headers).get_json()
    assert other_image["state"] == "unknown" and "godfather-login" in other_image["reason"]

    client.post("/api/compute/soda/pods/pod1/action", json={"action": "stop"}, headers=officer_headers)
    stopped = client.get(url, headers=officer_headers).get_json()
    assert stopped["state"] == "unknown" and stopped["reason"] == "The pod is not running"
    assert client.get("/api/compute/soda/pods/nope/members/connected", headers=officer_headers).status_code == 404


def test_presence_script_finds_member_and_officer_sessions():
    import os
    import subprocess

    from modules.godfather import presence

    # A fake ps lists a member session, an officer shell whose environment names its user, and an unrelated process
    officer = subprocess.Popen(["sleep", "30"], env={**os.environ, "GODFATHER_USER": "bob"})
    try:
        fake = (
            "test() { return 0; }; ps() { printf '%s\\n' "
            "\"  12   340 su - godfather_alice -c cd '/workspace/users/alice' && exec bash\" "
            f'"  {officer.pid}    25 bash --rcfile /etc/godfather/admin.bashrc -i" '
            "'   1  9999 sleep infinity'; }; "
        )
        result = subprocess.run(["bash", "-c", fake + presence.SCRIPT], capture_output=True, text=True, check=True)
    finally:
        officer.kill()
        officer.wait()
    assert presence.parse(result.stdout) == [
        {"username": "alice", "is_admin": False, "seconds": 340},
        {"username": "bob", "is_admin": True, "seconds": 25},
    ]


@pytest.mark.parametrize(
    "image_name", ["ghcr.io/theaisocietyasu/godfather-base:2.1.0", "nvidia/cuda:12.0", "nope/missing:1"]
)
def test_pods_need_a_current_godfather_base_image(client, officer_headers, runpod, image_name):
    answer = _create(client, officer_headers, image_name=image_name)
    assert answer.status_code == 422 and runpod.calls == []
    saved = client.put("/api/compute/soda/settings", json={"pod_image": image_name}, headers=officer_headers)
    assert saved.status_code == 422


def test_an_image_built_from_godfather_base_passes(client, officer_headers, runpod):
    answer = _create(client, officer_headers, image_name="ghcr.io/example/custom:1")
    assert answer.status_code == 201
    pod = answer.get_json()["pod"]
    assert pod["image_version"] == "2.2.0" and pod["image_current"] is True and pod["admin_enabled"] is False


def test_a_pod_from_before_the_check_must_be_recreated(client, member_client, officer_headers, runpod):
    from core.db import db_connect
    from modules.godfather.models import ComputePod, ComputeSession

    _create(client, officer_headers, is_public=True, allowed_users=[MEMBER_DISCORD_ID])
    db = db_connect.SessionLocal()
    db.query(ComputePod).update({"image_version": None, "image_digest": None, "admin_enabled": True})
    row = db.query(ComputePod).one()
    db.add(
        ComputeSession(
            organization_id=row.organization_id,
            pod_id="pod1",
            title="workshop",
            start_at=datetime.datetime(2099, 1, 1),
            stop_at=datetime.datetime(2099, 1, 1, 2),
        )
    )
    db.commit()
    db.close()
    listed = client.get("/api/compute/soda/pods", headers=officer_headers).get_json()["pods"][0]
    assert listed["image_current"] is False
    refused = member_client.post("/api/compute/soda/me/pods/pod1/connect", json={"public_key": _user_key()})
    assert refused.status_code == 409 and "recreate" in refused.get_json()["error"]

    done = client.post("/api/compute/soda/pods/pod1/action", json={"action": "recreate"}, headers=officer_headers)
    assert done.status_code == 200
    new_id = done.get_json()["id"]
    assert done.get_json()["replaced"] == "pod1" and new_id != "pod1"
    assert ("delete", "pod1") in runpod.calls
    db = db_connect.SessionLocal()
    row = db.query(ComputePod).one()
    assert (row.pod_id, row.is_public, row.allowed_users, row.admin_enabled) == (
        new_id,
        True,
        [MEMBER_DISCORD_ID],
        False,
    )
    assert row.image_version == "2.3.0" and str(row.image_digest).startswith("sha256:")
    assert [session.pod_id for session in db.query(ComputeSession).all()] == [new_id]
    db.close()
    ok = member_client.post(f"/api/compute/soda/me/pods/{new_id}/connect", json={"public_key": _user_key()})
    assert ok.status_code == 200


def test_an_empty_minimum_turns_the_image_check_off(client, officer_headers, runpod, monkeypatch):
    from core.config import config

    monkeypatch.setattr(config, "GODFATHER_MIN_IMAGE_VERSION", "")
    answer = _create(client, officer_headers, image_name="nvidia/cuda:12.0")
    assert answer.status_code == 201 and runpod.calls[0][1]["image"] == "nvidia/cuda:12.0"
    assert answer.get_json()["pod"]["image_current"] is True


NEW_IMAGE = "ghcr.io/theaisocietyasu/godfather-base:2.4.0"
SETUP = {"repo": "https://github.com/example/workshop.git", "script": "pip install --user -r workshop/requirements.txt"}


class FakePodFiles:
    """PodFiles.open stand-in that records each member setup sent to a pod."""

    sent: list = []
    fail = False

    def __init__(self, host, port, private_key):
        from modules.godfather.files import FilesError

        if FakePodFiles.fail:
            raise FilesError("Could not connect to the pod", 502)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def put_member_setup(self, setup):
        FakePodFiles.sent.append(setup)


@pytest.fixture
def pod_files(monkeypatch):
    from modules.godfather.files import PodFiles

    FakePodFiles.sent, FakePodFiles.fail = [], False
    monkeypatch.setattr(PodFiles, "open", FakePodFiles)
    return FakePodFiles


def test_member_setup_is_checked_and_needs_image_2_4(client, officer_headers, runpod):
    old = _create(client, officer_headers, member_setup=SETUP)
    assert old.status_code == 422 and "2.4.0" in old.get_json()["error"] and runpod.calls == []
    for bad in (
        {"repo": "http://github.com/example/workshop.git"},
        {"repo": "file:///etc/passwd"},
        {"repo": "https://github.com/example/work shop"},
        {"repo": "https://github.com/example/$(id)"},
        {"script": "x" * 20_001},
        {"other": "x"},
        "text",
    ):
        assert _create(client, officer_headers, image_name=NEW_IMAGE, member_setup=bad).status_code == 400
    created = _create(client, officer_headers, image_name=NEW_IMAGE, member_setup=SETUP)
    assert created.status_code == 201 and created.get_json()["pod"]["member_setup"] == SETUP
    empty = _create(client, officer_headers, image_name=NEW_IMAGE, member_setup={"repo": " ", "script": "\n"})
    assert empty.get_json()["pod"]["member_setup"] is None
    assert "member_setup" not in str(runpod.calls)


def test_member_setup_is_sent_to_the_pod_on_each_connection(client, member_client, officer_headers, runpod, pod_files):
    _create(client, officer_headers, image_name=NEW_IMAGE, is_public=True)
    key = {"public_key": _user_key()}
    assert member_client.post("/api/compute/soda/me/pods/pod1/connect", json=key).status_code == 200
    assert pod_files.sent == []

    saved = client.put("/api/compute/soda/pods/pod1", json={"member_setup": SETUP}, headers=officer_headers)
    assert saved.get_json()["pod"]["member_setup"] == SETUP
    member_client.post("/api/compute/soda/me/pods/pod1/connect", json=key)
    member_client.post("/api/compute/soda/me/pods/pod1/connect", json=key)
    assert pod_files.sent == [SETUP, SETUP]

    pod_files.fail = True
    assert member_client.post("/api/compute/soda/me/pods/pod1/connect", json=key).status_code == 200
    pod_files.fail = False

    cleared = client.put("/api/compute/soda/pods/pod1", json={"member_setup": None}, headers=officer_headers)
    assert cleared.get_json()["pod"]["member_setup"] is None
    member_client.post("/api/compute/soda/me/pods/pod1/connect", json=key)
    member_client.post("/api/compute/soda/me/pods/pod1/connect", json=key)
    assert pod_files.sent == [SETUP, SETUP, None]


def test_member_setup_on_an_old_pod_and_after_recreate(client, officer_headers, runpod, monkeypatch):
    from core.config import config

    _create(client, officer_headers)
    refused = client.put("/api/compute/soda/pods/pod1", json={"member_setup": SETUP}, headers=officer_headers)
    assert refused.status_code == 422 and "Recreate" in refused.get_json()["error"]

    monkeypatch.setattr(config, "GODFATHER_POD_IMAGE", NEW_IMAGE)
    _create(client, officer_headers, image_name=NEW_IMAGE, member_setup=SETUP)
    done = client.post("/api/compute/soda/pods/pod2/action", json={"action": "recreate"}, headers=officer_headers)
    assert done.status_code == 200
    pod = client.get(f"/api/compute/soda/pods/{done.get_json()['id']}", headers=officer_headers).get_json()["pod"]
    assert pod["member_setup"] == SETUP


def test_put_member_setup_writes_and_removes_the_files():
    from modules.godfather.files import MEMBER_SETUP_DIR, PodFiles

    commands: list[str] = []
    written: dict[str, str] = {}

    class Recorded(PodFiles):
        def _run(self, command: str) -> None:
            commands.append(command)

        def write_text(self, path: object, content: object) -> None:
            written[str(path)] = str(content)

    pod = Recorded(None, None)
    pod.put_member_setup({"repo": "https://github.com/example/workshop.git", "script": ""})
    assert written == {f"{MEMBER_SETUP_DIR}/repo": "https://github.com/example/workshop.git\n"}
    assert commands[0].startswith(f"mkdir -p {MEMBER_SETUP_DIR} && chmod 700 /workspace/.godfather ")
    assert commands[1] == f"rm -f -- {MEMBER_SETUP_DIR}/script"


def _godfather_tool(client, headers, tool, /, **arguments):
    response = client.post(f"/api/tools/{tool}", json=arguments, headers=headers)
    assert response.status_code == 200, (tool, response.get_json())
    return response.get_json()["result"]


@pytest.fixture
def godfather_agent(app, restore_soda_config, clear_tool_rates):
    from core.db import db_connect
    from modules.auth import machine_tokens

    with db_connect.SessionLocal() as db:
        org_id = _soda_id(db)
        value, _ = machine_tokens.issue(db, org_id=org_id, name="gf-agent", kind="agent", scopes=["godfather:manage"])
    return {"Authorization": f"Bearer {value}"}


def test_the_godfather_tools_manage_pods_sessions_and_settings(client, godfather_agent, runpod):
    call = functools.partial(_godfather_tool, client, godfather_agent)
    pod = call("godfather.create_pod", confirm=True, name="workshop", is_public=False)["pod"]
    assert pod["id"] == "pod1" and pod["created_by"].startswith("agent:gf-agent#")
    assert [pod["id"] for pod in call("godfather.pods")["pods"]] == ["pod1"]

    updated = call("godfather.update_pod", pod_id="pod1", allowed_users=[MEMBER_DISCORD_ID])["pod"]
    assert updated["allowed_users"] == [MEMBER_DISCORD_ID]
    assert MEMBER_DISCORD_ID in [
        member["discord_id"] for member in call("godfather.pod_members", pod_id="pod1")["access"]["allowed"]
    ]

    call("godfather.pod_action", confirm=True, pod_id="pod1", action="stop")
    assert runpod.pods["pod1"]["status"] == "EXITED"

    session = call(
        "godfather.add_session",
        confirm=True,
        pod_id="pod1",
        start_at="2099-10-09T00:00:00Z",
        stop_at="2099-10-09T02:00:00Z",
    )["session"]
    assert [session["id"] for session in call("godfather.sessions", pod_id="pod1")["sessions"]] == [session["id"]]
    assert call("godfather.delete_session", pod_id="pod1", session_id=session["id"]) == {"deleted": session["id"]}
    assert call("godfather.sessions", pod_id="pod1")["sessions"] == []

    image = "ghcr.io/theaisocietyasu/godfather-base:2.4.0"
    assert call("godfather.update_settings", pod_image=image)["settings"]["pod_image"] == image
    assert call("godfather.settings")["settings"]["pod_image"] == image
    assert call("godfather.update_settings", pod_image=None)["settings"]["pod_image"] is None


def test_the_godfather_file_tools_work_on_a_running_pod(client, godfather_agent, pod_fs):
    sftp, ssh, _ = pod_fs
    call = functools.partial(_godfather_tool, client, godfather_agent)
    call("godfather.create_pod", confirm=True, name="workshop")
    listed = call("godfather.list_files", pod_id="pod1")
    assert listed["path"] == "/workspace" and [file["name"] for file in listed["files"]] == ["data", "train.py"]
    assert call("godfather.read_file", pod_id="pod1", path="/workspace/train.py")["content"] == "print('hi')\n"
    call("godfather.write_file", confirm=True, pod_id="pod1", path="/workspace/a.txt", content="hello")
    assert sftp.files["/workspace/a.txt"] == b"hello"
    assert call("godfather.make_folder", pod_id="pod1", path="/workspace/out") == {"path": "/workspace/out"}
    assert "/workspace/out" in sftp.dirs
    call("godfather.move_file", pod_id="pod1", old_path="/workspace/a.txt", new_path="/workspace/b.txt")
    assert "/workspace/b.txt" in sftp.files and "/workspace/a.txt" not in sftp.files
    assert call("godfather.delete_file", confirm=True, pod_id="pod1", path="/workspace/b.txt") == {
        "deleted": "/workspace/b.txt"
    }
    assert ssh.commands == ["rm -rf -- /workspace/b.txt"]
