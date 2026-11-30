"""Apply PostGIS geography columns, triggers, RLS policies, and app role grants.

Revision ID: 002_rls_and_postgis
Revises: 05f219e02ea1
Create Date: 2026-11-30 19:45:00
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "002_rls_and_postgis"
down_revision: Union[str, Sequence[str], None] = "05f219e02ea1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _split_sql(sql_text: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    in_dollar = False
    i = 0
    n = len(sql_text)
    while i < n:
        if sql_text[i : i + 2] == "$$":
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = sql_text[i]
        if ch == "-" and not in_dollar and i + 1 < n and sql_text[i + 1] == "-":
            # skip comment to end of line
            while i < n and sql_text[i] != "\n":
                i += 1
            continue
        if ch == ";" and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def upgrade() -> None:
    sql_path = Path(__file__).resolve().parents[3] / "database" / "rls_and_postgis.sql"
    sql_text = sql_path.read_text(encoding="utf-8")
    conn = op.get_bind()
    for stmt in _split_sql(sql_text):
        conn.exec_driver_sql(stmt)


def downgrade() -> None:
    conn = op.get_bind()
    for stmt in _split_sql(
        """
        DROP TRIGGER IF EXISTS trg_incidents_geom ON incidents;
        DROP TRIGGER IF EXISTS trg_hospitals_geom ON hospitals;
        DROP TRIGGER IF EXISTS trg_shelters_geom ON shelters;
        DROP TRIGGER IF EXISTS trg_resource_centers_geom ON resource_centers;
        DROP FUNCTION IF EXISTS sync_geog_point();
        ALTER TABLE profiles DISABLE ROW LEVEL SECURITY;
        ALTER TABLE incidents DISABLE ROW LEVEL SECURITY;
        ALTER TABLE incident_reports DISABLE ROW LEVEL SECURITY;
        ALTER TABLE incident_attachments DISABLE ROW LEVEL SECURITY;
        ALTER TABLE incident_extractions DISABLE ROW LEVEL SECURITY;
        ALTER TABLE incident_predictions DISABLE ROW LEVEL SECURITY;
        ALTER TABLE notifications DISABLE ROW LEVEL SECURITY;
        ALTER TABLE resource_allocations DISABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY;
        """
    ):
        conn.exec_driver_sql(stmt)
