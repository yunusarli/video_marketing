"""project repository

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name, kind in (
        ("repo_url", sa.String(length=500)),
        ("repo_branch", sa.String(length=200)),
        ("repo_commit", sa.String(length=64)),
        ("repo_error", sa.Text()),
    ):
        op.add_column("project", sa.Column(name, kind, nullable=False, server_default=""))
        op.alter_column("project", name, server_default=None)
    op.add_column(
        "project", sa.Column("repo_fetched_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    for name in ("repo_fetched_at", "repo_error", "repo_commit", "repo_branch", "repo_url"):
        op.drop_column("project", name)
