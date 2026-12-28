"""Deployment health checks."""

from core.db import db_connect
from core.jobs import JobBusy, defer, job


# runs every minute, but only looks at orgs that are deploying right now. most minutes thats nobody.
@job("hosting.check_deployments", cron="* * * * *", audit=False)
def check_deployments() -> None:
    """Queue one deployment check for each org with a deploying app, and one for the shared apps."""
    from hosting import deploys

    db = db_connect.SessionLocal()
    try:
        orgs = deploys.deploying_orgs(db)
    finally:
        db.close()
    for org_id in orgs:
        try:
            defer("hosting.check_org_deployments", org_id=org_id)
        except JobBusy:
            deploys.logger.info("deployment check already queued org=%s", org_id)


@job("hosting.check_org_deployments", audit=False, heavy=True, once=("org_id",))
def check_org_deployments(org_id: int | None) -> None:
    """Mark the org's deploying apps healthy or failed from their health path. None checks the shared apps."""
    from hosting import deploys

    db = db_connect.SessionLocal()
    try:
        result = deploys.check_deployments(db, org_id=org_id)
        if result["healthy"] or result["failed"]:
            deploys.logger.info("deployments checked org=%s %s", org_id, result)
    finally:
        db.close()
