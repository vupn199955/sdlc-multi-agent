"""Store Technical Lead reviews and link implementation tickets to stories."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def app_id() -> sa.Column:
    return sa.Column(
        "id", sa.BigInteger(), primary_key=True,
        server_default=sa.text("nextval('public.app_id_seq')"),
    )


def created_at() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.add_column("requirements_tasks", sa.Column("parent_task_id", sa.BigInteger()), schema="public")
    op.add_column("requirements_tasks", sa.Column("layer", sa.Text()), schema="public")
    op.create_unique_constraint("uq_tasks_project_id", "requirements_tasks", ["project_id", "id"], schema="public")
    op.create_unique_constraint("uq_tasks_parent_layer", "requirements_tasks", ["parent_task_id", "layer"], schema="public")
    op.create_foreign_key(
        "fk_tasks_parent", "requirements_tasks", "requirements_tasks",
        ["project_id", "parent_task_id"], ["project_id", "id"],
        source_schema="public", referent_schema="public", ondelete="CASCADE",
    )
    op.create_check_constraint(
        "ck_tasks_parent_layer", "requirements_tasks",
        "(parent_task_id IS NULL AND layer IS NULL) OR "
        "(parent_task_id IS NOT NULL AND parent_task_id <> id AND layer IS NOT NULL AND layer IN ('frontend', 'backend'))",
        schema="public",
    )

    op.create_table(
        "technical_lead_sessions", app_id(),
        sa.Column("project_id", sa.BigInteger(), sa.ForeignKey("public.projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("story_id", sa.BigInteger()),
        sa.Column("thread_id", sa.Text(), unique=True),
        created_at(),
        sa.ForeignKeyConstraint(
            ["project_id", "story_id"], ["public.requirements_tasks.project_id", "public.requirements_tasks.id"],
            ondelete="CASCADE",
        ),
        schema="public",
    )
    op.create_index("ix_technical_lead_sessions_project", "technical_lead_sessions", ["project_id", "id"], schema="public")
    op.create_table(
        "technical_lead_turns", app_id(),
        sa.Column("session_id", sa.BigInteger(), sa.ForeignKey("public.technical_lead_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("reply_markdown", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("review", sa.JSON()),
        sa.Column("story_revision", sa.Integer(), nullable=False),
        sa.Column("superseded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("applied", sa.JSON()),
        schema="public",
    )
    op.create_index("ix_technical_lead_turns_session", "technical_lead_turns", ["session_id", "id"], schema="public")
    op.create_table(
        "technical_lead_comments",
        sa.Column("id", sa.BigInteger(), sa.ForeignKey("public.technical_lead_turns.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("project_id", sa.BigInteger(), nullable=False),
        sa.Column("story_id", sa.BigInteger(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("body_markdown", sa.Text(), nullable=False),
        created_at(),
        sa.ForeignKeyConstraint(
            ["project_id", "story_id"], ["public.requirements_tasks.project_id", "public.requirements_tasks.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("outcome IN ('blocked', 'ready')", name="ck_technical_lead_comment_outcome"),
        schema="public",
    )
    op.create_index("ix_technical_lead_comments_story", "technical_lead_comments", ["story_id", "id"], schema="public")


def downgrade() -> None:
    op.drop_table("technical_lead_comments", schema="public")
    op.drop_table("technical_lead_turns", schema="public")
    op.drop_table("technical_lead_sessions", schema="public")
    op.drop_constraint("ck_tasks_parent_layer", "requirements_tasks", schema="public", type_="check")
    op.drop_constraint("fk_tasks_parent", "requirements_tasks", schema="public", type_="foreignkey")
    op.drop_constraint("uq_tasks_parent_layer", "requirements_tasks", schema="public", type_="unique")
    op.drop_constraint("uq_tasks_project_id", "requirements_tasks", schema="public", type_="unique")
    op.drop_column("requirements_tasks", "layer", schema="public")
    op.drop_column("requirements_tasks", "parent_task_id", schema="public")
