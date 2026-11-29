"""What the open org pages show: the org summary, its members and its counts. No Flask here."""

from sqlalchemy import func

from modules.members.models import User, UserOrganizationMembership
from modules.organizations.models import Organization
from modules.points.models import Points
from modules.points.submodules.store.models import Order, Product


def org_summary(org: Organization) -> dict:
    return {"name": org.name, "prefix": org.prefix, "description": org.description}


def members(db, org: Organization, show_details: bool) -> list[dict]:
    """The org's active members. Email and student id only with show_details."""
    rows = (
        db.query(User)
        .join(UserOrganizationMembership, User.id == UserOrganizationMembership.user_id)
        .filter(UserOrganizationMembership.organization_id == org.id, UserOrganizationMembership.is_active)
        .all()
    )
    result = []
    for user in rows:
        entry = {
            "id": user.id,
            "name": user.name,
            "username": user.username,
            "discord_linked": bool(user.discord_id),
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }
        if show_details:
            entry.update({"email": user.email, "asu_id": user.student_id})
        result.append(entry)
    return result


def stats(db, org: Organization) -> dict:
    """Counts of the org's active members, products and orders, and the points it awarded."""
    member_count = (
        db.query(UserOrganizationMembership)
        .filter(UserOrganizationMembership.organization_id == org.id, UserOrganizationMembership.is_active)
        .count()
    )
    total_points = db.query(func.sum(Points.points)).filter(Points.organization_id == org.id).scalar() or 0
    return {
        "user_count": member_count,
        "total_points_awarded": float(total_points),
        "product_count": db.query(Product).filter(Product.organization_id == org.id).count(),
        "order_count": db.query(Order).filter(Order.organization_id == org.id).count(),
    }
