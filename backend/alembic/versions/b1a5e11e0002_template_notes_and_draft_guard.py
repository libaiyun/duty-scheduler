"""template change notes + single draft guard

Revision ID: b1a5e11e0002
Revises: b1a5e11e0001
Create Date: 2026-12-05
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b1a5e11e0002"
down_revision: Union[str, Sequence[str], None] = "b1a5e11e0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 版本变更说明
    op.add_column(
        "cycle_template_versions",
        sa.Column("change_note", sa.String(length=200), nullable=True),
    )
    # 每个模板至多一个草稿
    op.create_index(
        "uq_version_one_draft",
        "cycle_template_versions",
        ["template_id"],
        unique=True,
        postgresql_where=sa.text("is_draft"),
    )
    # duty_shifts.template_id 冗余（可由 template_version_id 反查），删除
    op.drop_column("duty_shifts", "template_id")


def downgrade() -> None:
    op.add_column("duty_shifts", sa.Column("template_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "duty_shifts_template_id_fkey",
        "duty_shifts", "cycle_templates", ["template_id"], ["id"],
    )
    op.drop_index("uq_version_one_draft", table_name="cycle_template_versions")
    op.drop_column("cycle_template_versions", "change_note")
