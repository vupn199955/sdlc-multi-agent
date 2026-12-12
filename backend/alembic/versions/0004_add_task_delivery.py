"""Track a coding session's worktree and publishing progress."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TEXT_COLUMNS = (
    "worktree_path", "task_branch", "base_branch", "base_commit",
    "delivery_commit", "pending_commit", "delivery_body", "pr_url", "delivery_message",
)


def upgrade() -> None:
    for name in TEXT_COLUMNS:
        op.add_column("coding_sessions", sa.Column(name, sa.Text()), schema="public")
    op.add_column(
        "coding_sessions",
        sa.Column("delivery_status", sa.Text(), nullable=False, server_default="idle"),
        schema="public",
    )
    op.add_column(
        "coding_sessions",
        sa.Column("pending_pushed", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema="public",
    )


def downgrade() -> None:
    op.drop_column("coding_sessions", "pending_pushed", schema="public")
    op.drop_column("coding_sessions", "delivery_status", schema="public")
    for name in reversed(TEXT_COLUMNS):
        op.drop_column("coding_sessions", name, schema="public")
