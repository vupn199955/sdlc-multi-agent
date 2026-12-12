"""Persist background agent runs and replayable chat events."""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE public.coding_sessions ADD COLUMN ticket_id bigint
            REFERENCES public.requirements_tasks(id) ON DELETE SET NULL;
        CREATE TABLE public.agent_runs (
            id bigint PRIMARY KEY DEFAULT nextval('public.app_id_seq'),
            project_id bigint NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            agent text NOT NULL CHECK (agent IN ('coding', 'requirements', 'technicalLead')),
            session_id bigint NOT NULL,
            request_id uuid NOT NULL,
            operation text NOT NULL CHECK (operation IN ('message', 'review', 'publish')),
            message text NOT NULL,
            ticket_id bigint REFERENCES public.requirements_tasks(id) ON DELETE SET NULL,
            turn_id bigint,
            context jsonb,
            prior_messages jsonb,
            status text NOT NULL DEFAULT 'queued' CHECK
                (status IN ('queued','running','publishing','completed','failed','interrupted')),
            error text,
            UNIQUE (session_id, request_id)
        );
        CREATE UNIQUE INDEX agent_runs_active_session ON public.agent_runs(session_id)
            WHERE status IN ('queued','running','publishing');
        CREATE INDEX agent_runs_session_history ON public.agent_runs(session_id, id DESC);
        CREATE INDEX agent_runs_pending ON public.agent_runs(id) WHERE status = 'queued';
        CREATE INDEX agent_runs_project_activity ON public.agent_runs(project_id)
            WHERE status IN ('queued','running','publishing');
        CREATE TABLE public.agent_run_events (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            run_id bigint NOT NULL REFERENCES public.agent_runs(id) ON DELETE CASCADE,
            kind text NOT NULL,
            value text NOT NULL
        );
        CREATE INDEX agent_run_event_cursor ON public.agent_run_events(run_id, id);
    """)


def downgrade():
    op.execute("DROP TABLE public.agent_run_events, public.agent_runs")
    op.drop_column("coding_sessions", "ticket_id", schema="public")
