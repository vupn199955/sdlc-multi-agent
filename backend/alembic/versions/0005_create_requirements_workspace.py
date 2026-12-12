"""Store Requirements Agent sessions, turns, and project tasks."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def app_id() -> sa.Column:
    return sa.Column(
        "id", sa.BigInteger(), primary_key=True,
        server_default=sa.text("nextval('public.app_id_seq')"),
    )


def timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "requirements_sessions", app_id(),
        sa.Column("project_id", sa.BigInteger(), sa.ForeignKey("public.projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("thread_id", sa.Text(), unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        timestamp("created_at"),
        schema="public",
    )
    op.create_index("ix_requirements_sessions_project", "requirements_sessions", ["project_id", "id"], schema="public")
    op.create_table(
        "requirements_tasks", app_id(),
        sa.Column("project_id", sa.BigInteger(), sa.ForeignKey("public.projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body_markdown", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="analyzing"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        timestamp("created_at"),
        timestamp("updated_at"),
        sa.CheckConstraint("status IN ('analyzing', 'backlog', 'todo', 'in_progress', 'done')", name="requirements_task_status"),
        schema="public",
    )
    op.create_index("ix_requirements_tasks_project", "requirements_tasks", ["project_id", "id"], schema="public")
    op.create_table(
        "requirements_turns", app_id(),
        sa.Column("session_id", sa.BigInteger(), sa.ForeignKey("public.requirements_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("reply_markdown", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("proposal", sa.JSON()),
        sa.Column("target_task_id", sa.BigInteger()),
        sa.Column("target_revision", sa.Integer()),
        sa.Column("superseded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("applied_task", sa.JSON()),
        schema="public",
    )
    op.create_index("ix_requirements_turns_session", "requirements_turns", ["session_id", "id"], schema="public")


def downgrade() -> None:
    op.drop_table("requirements_turns", schema="public")
    op.drop_table("requirements_tasks", schema="public")
    op.drop_table("requirements_sessions", schema="public")
