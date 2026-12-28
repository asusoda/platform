"""Pod sessions: windows when a pod should run. No Flask here.

The godfather.schedule job starts a pod a few minutes before a session and stops it when the
session ends, unless another session on the same pod is still running. A pod already running
when its session begins is also stopped when the session ends. Pods without sessions are never
started or stopped by the job.
"""

# a gpu that runs overnight because someone forgot it is expensive. so instead of remembering, you say "workshop on
# friday 5 to 7", and the job turns it on a bit before and off after.

import datetime
from collections.abc import Callable
from typing import Any, cast

from core import hosting
from core.log import get_logger
from core.time import iso_utc, utcnow
from modules.godfather import base
from modules.godfather.models import ComputePod, ComputeSession

logger = get_logger("godfather.schedule")

START_LEAD = datetime.timedelta(minutes=10)
MAX_LENGTH = datetime.timedelta(hours=24)
MAX_UPCOMING = 100
MEMBER_UPCOMING = 20
SCHEDULE_ACTOR = "the session schedule"


def _parse_time(data: dict, key: str) -> datetime.datetime:
    value = data.get(key)
    if not isinstance(value, str):
        raise base.GodfatherError(f"{key} must be an ISO 8601 time with a timezone")
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise base.GodfatherError(f"{key} must be an ISO 8601 time with a timezone") from error
    if parsed.tzinfo is None:
        raise base.GodfatherError(f"{key} needs a timezone, such as -07:00 or Z")
    return parsed.astimezone(datetime.UTC).replace(tzinfo=None)


def session_dict(row: ComputeSession) -> dict:
    return {
        "id": row.id,
        "pod_id": row.pod_id,
        "title": row.title,
        "start_at": iso_utc(row.start_at),
        "stop_at": iso_utc(row.stop_at),
        "started": bool(row.started),
        "finished": bool(row.finished),
        "created_by": row.created_by,
    }


def member_sessions(db, org_id: int, discord_id: str, now=None) -> list[dict]:
    """Upcoming sessions on the pods this member may connect to, running or not, soonest first."""
    now = now or utcnow()
    pods = {
        row.pod_id: row
        for row in db.query(ComputePod).filter_by(organization_id=org_id)
        if base.may_connect(row, discord_id)
    }
    if not pods:
        return []
    rows = (
        db.query(ComputeSession)
        .filter(
            ComputeSession.organization_id == org_id,
            ComputeSession.pod_id.in_(list(pods)),
            ComputeSession.finished.is_(False),
            ComputeSession.stop_at > now,
        )
        .order_by(ComputeSession.start_at)
        .limit(MEMBER_UPCOMING)
        .all()
    )
    return [
        {
            "pod_id": row.pod_id,
            "pod_name": pods[row.pod_id].name,
            "title": row.title,
            "start_at": iso_utc(row.start_at),
            "stop_at": iso_utc(row.stop_at),
            "pod_starts_at": iso_utc(row.start_at - START_LEAD),
        }
        for row in rows
    ]


def list_sessions(db, org_id: int, pod_id: str) -> list[dict]:
    base.find_pod(db, org_id, pod_id)
    rows = (
        db.query(ComputeSession)
        .filter_by(organization_id=org_id, pod_id=pod_id)
        .order_by(ComputeSession.start_at)
        .all()
    )
    return [session_dict(row) for row in rows]


def add_session(db, org_id: int, pod_id: str, data: object, creator: str | None, now=None) -> dict:
    """Schedule a window for a pod. Commits."""
    base.find_pod(db, org_id, pod_id)
    if not isinstance(data, dict):
        raise base.GodfatherError("Send start_at and stop_at")
    data = cast(dict, data)
    start, stop = _parse_time(data, "start_at"), _parse_time(data, "stop_at")
    now = now or utcnow()
    if stop <= start:
        raise base.GodfatherError("stop_at must be after start_at")
    if stop - start > MAX_LENGTH:
        raise base.GodfatherError("A session can be at most 24 hours long")
    if stop <= now:
        raise base.GodfatherError("stop_at is in the past")
    title = data.get("title")
    if title is not None and (not isinstance(title, str) or len(title) > 200):
        raise base.GodfatherError("title must be text of at most 200 characters")
    upcoming = db.query(ComputeSession).filter_by(organization_id=org_id, pod_id=pod_id, finished=False).count()
    if upcoming >= MAX_UPCOMING:
        raise base.GodfatherError(f"A pod can have at most {MAX_UPCOMING} upcoming sessions")
    row = ComputeSession(
        organization_id=org_id, pod_id=pod_id, title=title, start_at=start, stop_at=stop, created_by=creator
    )
    db.add(row)
    db.commit()
    return session_dict(row)


def delete_session(db, org_id: int, pod_id: str, session_id: int) -> None:
    """Remove a session. A pod the job already started for it is stopped at the next run. Commits."""
    row = db.query(ComputeSession).filter_by(organization_id=org_id, pod_id=pod_id, id=session_id).first()
    if row is None:
        raise base.GodfatherError("Session not found", 404)
    # cant just delete it, the pod is running right now because of this row. so say "it ends now" and the next run
    # stops the pod like normal.
    if row.started and not row.finished:
        row.stop_at = utcnow()
    else:
        db.delete(row)
    db.commit()


def run(db, now=None, client_for: Callable[[Any, int, str], hosting.HostingClient] | None = None) -> dict:
    """Start pods whose session is about to begin and stop pods whose sessions have ended. Commits.

    client_for takes the db, the org id and the provider name.
    """
    now = now or utcnow()
    client_for = client_for or base.get_client
    clients: dict[tuple[int, str], hosting.HostingClient] = {}
    result = {"started": [], "stopped": [], "failed": []}
    for (org_id, pod_id), sessions in _due_by_pod(db, now).items():
        pod = db.query(ComputePod).filter_by(organization_id=org_id, pod_id=pod_id).first()
        if pod is None:
            for session in sessions:
                session.finished = True
            db.commit()
            continue
        try:
            key = (org_id, pod.provider)
            if key not in clients:
                clients[key] = client_for(db, org_id, pod.provider)
            _apply_sessions(pod, sessions, clients[key], now, result)
        # nothing gets marked as done here, so the next run just tries again.
        except base.GodfatherError as error:
            logger.warning("godfather schedule failed org=%s pod=%s: %s", org_id, pod_id, error.message)
            result["failed"].append(pod_id)
        db.commit()
    if result["started"] or result["stopped"]:
        logger.info("godfather schedule started=%s stopped=%s", result["started"], result["stopped"])
    return result


def _due_by_pod(db, now: datetime.datetime) -> dict[tuple[int, str], list[ComputeSession]]:
    """The unfinished sessions that have begun or are about to, by org id and pod id."""
    due = (
        db.query(ComputeSession)
        .filter(ComputeSession.finished.is_(False), ComputeSession.start_at <= now + START_LEAD)
        .order_by(ComputeSession.organization_id, ComputeSession.pod_id)
        .all()
    )
    by_pod: dict[tuple[int, str], list[ComputeSession]] = {}
    for session in due:
        by_pod.setdefault((session.organization_id, session.pod_id), []).append(session)
    return by_pod


# look at all sessions of one pod together. two workshops can overlap, and the end of the first one shouldnt kill
# the second.
def _apply_sessions(
    pod: ComputePod, sessions: list[ComputeSession], client: hosting.HostingClient, now, result: dict[str, list]
) -> None:
    """Start or stop one pod for its due sessions, and add it to result. Raises GodfatherError."""
    active = [session for session in sessions if session.stop_at > now]
    ended = [session for session in sessions if session.stop_at <= now]
    if active and not all(session.started for session in active):
        if base.pod_status(base.call(client.get_pod, pod.pod_id), pod.provider) != "RUNNING":
            base.call(client.start_pod, pod.pod_id)
            result["started"].append(pod.pod_id)
            base.announce(pod.organization_id, pod.name, pod.pod_id, "start", SCHEDULE_ACTOR)
        for session in active:
            session.started = True
    if ended and not active and any(session.started for session in ended):
        base.call(client.stop_pod, pod.pod_id)
        result["stopped"].append(pod.pod_id)
        base.announce(pod.organization_id, pod.name, pod.pod_id, "stop", SCHEDULE_ACTOR)
    for session in ended:
        session.finished = True
