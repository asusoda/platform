"""rename the alert_* feed tables to feed_*, webhooks:manage to alerts:manage, and add the calendar schedule

The tables alert_feeds, alert_posts and alert_runs become feeds, feed_posts and feed_runs, with their keys,
constraints, sequences and index. Each stored webhooks:manage scope becomes alerts:manage. An org whose
tool groups allow access also allows alerts, where the alert tools are now. Organizations get the calendar
sync schedule, the time and error of the last sync, and the Notion properties it found missing.

Revision ID: a99eddf1ca19
Revises: cd5b737f15ca
Create Date: 2026-11-29 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a99eddf1ca19"
down_revision: str | Sequence[str] | None = "cd5b737f15ca"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
# Export Alembic metadata names so static analyzers treat them as intentionally used.
__all__ = ("revision", "down_revision", "branch_labels", "depends_on", "upgrade", "downgrade")

TABLES = (("alert_feeds", "feeds"), ("alert_posts", "feed_posts"), ("alert_runs", "feed_runs"))
# Named constraints that do not start with the table name: (table index in TABLES, old name, new name)
UNIQUES = (
    (0, "uq_alert_feed_key", "uq_feed_key", ["organization_id", "key"]),
    (1, "uq_alert_post_item", "uq_feed_post_item", ["feed_id", "item_key"]),
)
FOREIGN_KEY = (0, "fk_alert_feeds_destination", "fk_feeds_destination")
INDEX = (2, "ix_alert_runs_feed_id", "ix_feed_runs_feed_id")
OLD_SCOPE, NEW_SCOPE = "webhooks:manage", "alerts:manage"
OLD_GROUP, NEW_GROUP = "access", "alerts"
CALENDAR_COLUMNS = (
    ("calendar_sync_cron", sa.String(length=100)),
    ("calendar_last_attempt_at", sa.DateTime()),
    ("calendar_last_error", sa.String(length=1000)),
    ("calendar_missing_properties", sa.JSON()),
)

organizations = sa.table("organizations", sa.column("id", sa.Integer), sa.column("config", sa.JSON))
# Each table and its JSON columns that hold scope lists
SCOPE_COLUMNS = (
    ("machine_tokens", ("scopes",)),
    ("oauth_requests", ("requested_scopes", "scopes")),
    ("oauth_grants", ("scopes",)),
)


def _rename_scopes(bind, old: str, new: str) -> None:
    for name, columns in SCOPE_COLUMNS:
        table = sa.table(name, sa.column("id", sa.Integer), *(sa.column(c, sa.JSON) for c in columns))
        for row in bind.execute(sa.select(table)).mappings().all():
            values = {}
            for column in columns:
                scopes = row[column]
                if isinstance(scopes, list) and old in scopes:
                    values[column] = [new if scope == old else scope for scope in scopes]
            if values:
                bind.execute(table.update().where(table.c.id == row["id"]).values(**values))


def _tool_groups(bind, add: bool) -> None:
    """Add alerts next to access in each org's closed list of tool groups, or take it out again."""
    for org_id, config in bind.execute(sa.select(organizations.c.id, organizations.c.config)).all():
        config = dict(config or {})
        mcp = config.get("mcp")
        groups = mcp.get("tool_groups") if isinstance(mcp, dict) else None
        if not isinstance(mcp, dict) or not isinstance(groups, list):
            continue
        if add and OLD_GROUP in groups and NEW_GROUP not in groups:
            changed = sorted([*groups, NEW_GROUP])
        elif not add and NEW_GROUP in groups:
            changed = [g for g in groups if g != NEW_GROUP]
        else:
            continue
        config = {**config, "mcp": {**mcp, "tool_groups": changed}}
        bind.execute(organizations.update().where(organizations.c.id == org_id).values(config=config))


def _rename_tables(bind, pairs: Sequence[tuple[str, str]]) -> None:
    """Rename each table. On Postgres also its key, foreign keys and id sequence, which carry the table name."""
    for old, new in pairs:
        op.rename_table(old, new)
        if bind.dialect.name != "postgresql":
            continue
        names = bind.execute(
            sa.text("SELECT conname FROM pg_constraint WHERE conrelid = CAST(:t AS regclass)"), {"t": new}
        ).scalars()
        for name in list(names):
            if name.startswith(f"{old}_"):
                op.execute(f'ALTER TABLE "{new}" RENAME CONSTRAINT "{name}" TO "{new}{name[len(old) :]}"')
        sequence = bind.execute(sa.text("SELECT pg_get_serial_sequence(:t, 'id')"), {"t": new}).scalar()
        if sequence and sequence.split(".")[-1].strip('"') == f"{old}_id_seq":
            op.execute(f'ALTER SEQUENCE {sequence} RENAME TO "{new}_id_seq"')


def _rename_named(bind, tables: Sequence[str], forward: bool) -> None:
    """Rename the unique constraints, the destination foreign key and the run index on the tables as now named.

    SQLite cannot rename a constraint, so it copies the table with the new names.
    """

    def names(old: str, new: str) -> tuple[str, str]:
        return (old, new) if forward else (new, old)

    fk_table, *fk_names = FOREIGN_KEY
    ix_table, *ix_names = INDEX
    if bind.dialect.name == "postgresql":
        for i, old, new, _ in UNIQUES:
            frm, to = names(old, new)
            op.execute(f'ALTER TABLE "{tables[i]}" RENAME CONSTRAINT "{frm}" TO "{to}"')
        frm, to = names(*fk_names)
        op.execute(f'ALTER TABLE "{tables[fk_table]}" RENAME CONSTRAINT "{frm}" TO "{to}"')
        frm, to = names(*ix_names)
        op.execute(f'ALTER INDEX "{frm}" RENAME TO "{to}"')
        return
    for i, old, new, columns in UNIQUES:
        frm, to = names(old, new)
        with op.batch_alter_table(tables[i], recreate="always") as batch:
            batch.drop_constraint(frm, type_="unique")
            batch.create_unique_constraint(to, columns)
            if i == fk_table:
                fk_from, fk_to = names(*fk_names)
                batch.drop_constraint(fk_from, type_="foreignkey")
                batch.create_foreign_key(fk_to, "webhooks", ["destination_id"], ["id"])
    frm, to = names(*ix_names)
    op.drop_index(frm, table_name=tables[ix_table])
    op.create_index(to, tables[ix_table], ["feed_id"], unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    _rename_tables(bind, TABLES)
    _rename_named(bind, [new for _, new in TABLES], forward=True)
    with op.batch_alter_table("organizations", schema=None) as batch:
        for name, kind in CALENDAR_COLUMNS:
            batch.add_column(sa.Column(name, kind, nullable=True))
    _rename_scopes(bind, OLD_SCOPE, NEW_SCOPE)
    _tool_groups(bind, add=True)


def downgrade() -> None:
    bind = op.get_bind()
    _tool_groups(bind, add=False)
    _rename_scopes(bind, NEW_SCOPE, OLD_SCOPE)
    with op.batch_alter_table("organizations", schema=None) as batch:
        for name, _ in reversed(CALENDAR_COLUMNS):
            batch.drop_column(name)
    _rename_named(bind, [new for _, new in TABLES], forward=False)
    _rename_tables(bind, [(new, old) for old, new in TABLES])
