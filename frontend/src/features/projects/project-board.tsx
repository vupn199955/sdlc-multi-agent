import { useEffect, useState } from "react";
import { projectActivity } from "@/features/projects/api";
import type { ActiveChat } from "@/features/runs/api";
import type { LaunchChat } from "@/features/tickets/ticket-board";
import { TicketBoard } from "@/features/tickets/ticket-board";
import { workspaceLink } from "@/workspace/workspace-navigation";

const agents = [
  {
    view: "requirements",
    name: "Requirements Agent",
    description: "Draft, review, and track project tasks.",
  },
  {
    view: "technicalLead",
    name: "Technical Lead Agent",
    description:
      "Review stories for blockers and draft implementation tickets.",
  },
  {
    view: "coding",
    name: "Coding Agent",
    description: "Implement changes and review pull request status.",
  },
] as const;

export function ProjectBoard({
  projectId,
  onLaunch,
}: {
  projectId: number;
  onLaunch: LaunchChat;
}) {
  const [runs, setRuns] = useState<ActiveChat[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let fetching = false;
    async function refresh() {
      if (fetching || document.hidden) return;
      fetching = true;
      try {
        const result = await projectActivity(projectId, controller.signal);
        if (!controller.signal.aborted) {
          setRuns(result);
          setError("");
        }
      } catch (error) {
        if (!controller.signal.aborted)
          setError(
            error instanceof Error ? error.message : "Could not load activity.",
          );
      } finally {
        fetching = false;
      }
    }
    void refresh();
    const interval = window.setInterval(refresh, 3000);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      controller.abort();
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [projectId]);
  return (
    <>
      {error && (
        <p role="alert" className="agent-error">
          {error}
        </p>
      )}
      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {agents.map((agent) => {
          const active = runs?.filter((run) => run.agent === agent.view) ?? [];
          const count = new Set(
            active.map((run) => run.ticket_id).filter((id) => id !== null),
          ).size;
          return (
            <section key={agent.view} className="workflow-card min-w-0">
              <a
                className="workflow-link font-semibold"
                href={workspaceLink(projectId, agent.view)}
              >
                {agent.name} →
              </a>
              <p className="text-sm">{agent.description}</p>
              <p className="text-xs font-semibold">
                {error
                  ? "Activity unavailable"
                  : !runs
                    ? "Loading activity…"
                    : `${active.length ? "Working" : "Idle"} · ${count} ${count === 1 ? "ticket" : "tickets"}`}
              </p>
              {active.length > 0 && (
                <ul className="grid gap-1">
                  {active.map((run) => (
                    <li key={run.id}>
                      <a
                        className="workflow-link block truncate text-sm"
                        href={workspaceLink(
                          projectId,
                          agent.view,
                          run.session_id,
                        )}
                      >
                        {run.ticket_id ? `#${run.ticket_id} · ` : ""}Chat{" "}
                        {run.session_id} · {run.status}
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
      <TicketBoard
        onLaunch={onLaunch}
        projectId={projectId}
        runs={runs ?? []}
      />
    </>
  );
}
