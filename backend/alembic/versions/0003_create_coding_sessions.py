"""Associate Codex threads with projects."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "coding_sessions",
        sa.Column(
            "id",
            sa.BigInteger(),
            server_default=sa.text("nextval('public.app_id_seq')"),
            primary_key=True,
        ),
        sa.Column(
            "project_id",
            sa.BigInteger(),
            sa.ForeignKey("public.projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("thread_id", sa.Text(), unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        schema="public",
    )
    op.create_index("ix_coding_sessions_project_id", "coding_sessions", ["project_id"], schema="public")


def downgrade() -> None:
    op.drop_table("coding_sessions", schema="public")
