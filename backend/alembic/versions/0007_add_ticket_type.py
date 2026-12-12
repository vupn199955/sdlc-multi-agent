"""Classify requirements stories and implementation tickets."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "requirements_tasks",
        sa.Column("ticket_type", sa.Text(), nullable=False, server_default="story"),
        schema="public",
    )
    op.execute("UPDATE public.requirements_tasks SET ticket_type = 'task' WHERE parent_task_id IS NOT NULL")
    op.create_check_constraint(
        "ck_requirements_ticket_type", "requirements_tasks", "ticket_type IN ('story', 'task', 'bug')", schema="public",
    )


def downgrade() -> None:
    op.drop_constraint("ck_requirements_ticket_type", "requirements_tasks", type_="check", schema="public")
    op.drop_column("requirements_tasks", "ticket_type", schema="public")
