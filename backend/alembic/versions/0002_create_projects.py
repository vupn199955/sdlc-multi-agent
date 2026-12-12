"""Create the projects table."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column(
            "id",
            sa.BigInteger(),
            server_default=sa.text("nextval('public.app_id_seq')"),
            primary_key=True,
        ),
        sa.Column("owner", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("ssh_url", sa.Text(), nullable=False),
        sa.Column("clone_path", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("ssh_url", name="uq_projects_ssh_url"),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("projects", schema="public")
