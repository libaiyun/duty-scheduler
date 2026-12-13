"""leave flow: reject reason + withdraw_pending + leave events

Revision ID: b1a5e11e0003
Revises: b1a5e11e0002
Create Date: 2026-12-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b1a5e11e0003"
down_revision: Union[str, Sequence[str], None] = "b1a5e11e0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE leavestatus ADD VALUE IF NOT EXISTS 'withdraw_pending'")
    op.add_column(
        "leave_requests",
        sa.Column("reject_reason", sa.String(length=200), nullable=True),
    )
    op.create_table(
        "leave_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("leave_id", sa.Integer(), sa.ForeignKey("leave_requests.id"), nullable=False),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("persons.id"), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_leave_events_leave_id", "leave_events", ["leave_id"])


def downgrade() -> None:
    op.drop_index("ix_leave_events_leave_id", table_name="leave_events")
    op.drop_table("leave_events")
    op.drop_column("leave_requests", "reject_reason")
    # PostgreSQL 不支持直接删除枚举值，withdraw_pending 保留
