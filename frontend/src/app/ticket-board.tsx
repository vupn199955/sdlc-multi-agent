import { useEffect, useRef, useState } from "react";
import {
  type ActiveChat,
  type Agent,
  createCodingSession,
  createRequirementsSession,
  createTechnicalLeadSession,
  listRequirementsTasks,
  type RequirementsTaskSummary,
  runTechnicalReview,
  selectTechnicalLeadStory,
  type TicketType,
} from "@/services/api";
import { BoardTicketDetail } from "./board-ticket-detail";
import { taskStatuses, ticketTypeLabels } from "./project-task-detail";
import { workspaceLink } from "./workspace-navigation";

const ticketTypePaths: Record<TicketType, string> = {
  story:
    "M8 13c-1-1-2.5-1.5-5-1.5V3c2.5 0 4 .5 5 1.5m0 8.5c1-1 2.5-1.5 5-1.5V3c-2.5 0-4 .5-5 1.5m0 8.5V4.5",
  task: "m3.5 8 3 3 6-6",
  bug: "M5 5.5h6v4a3 3 0 0 1-6 0v-4Zm1.5 0V4a1.5 1.5 0 0 1 3 0v1.5M5 7 3 6M5 9H2.5M5.4 11l-2 2M11 7l2-1m-2 3h2.5m-2.9 2 2 2M8 8v4.5",
};

const actionLabels: Record<Agent, string> = {
  coding: "Start coding chat",
  requirements: "Update/review story",
  technicalLead: "Start technical review",
};

function ticketActions(ticket: RequirementsTaskSummary): Agent[] {
  if (ticket.status === "backlog" && ticket.ticket_type === "story")
    return ["technicalLead", "requirements"];
  if (
    ticket.status === "todo" &&
    (ticket.ticket_type === "task" || ticket.ticket_type === "bug")
  )
    return ["coding"];
  return [];
}

type BoardState =
  | { status: "loading" }
  | { status: "loaded"; tickets: RequirementsTaskSummary[] }
  | { status: "error"; message: string };

export function TicketBoard({
  projectId,
  runs,
}: {
  projectId: number;
  runs: ActiveChat[];
}) {
  const [board, setBoard] = useState<BoardState>({ status: "loading" });
  const dialog = useRef<HTMLDialogElement>(null);
  const detailTriggerId = useRef<number>(null);
  const [detailId, setDetailId] = useState<number>();
  const loading = board.status === "loading";

  const [creating, setCreating] = useState<{
    ticketId: number;
    agent: Agent;
  }>();
  const [createError, setCreateError] = useState("");
  async function startChat(ticketId: number, agent: Agent) {
    const origin = window.location.hash;
    setCreating({ ticketId, agent });
    setCreateError("");
    try {
      let sessionId: number;
      if (agent === "technicalLead") {
        const session = await createTechnicalLeadSession(projectId);
        sessionId = session.id;
        await selectTechnicalLeadStory(projectId, sessionId, ticketId);
        await runTechnicalReview(projectId, sessionId);
      } else if (agent === "requirements") {
        sessionId = (await createRequirementsSession(projectId)).id;
      } else {
        sessionId = (await createCodingSession(projectId, ticketId)).id;
      }
      if (window.location.hash === origin)
        window.location.hash = workspaceLink(
          projectId,
          agent,
          sessionId,
          ticketId,
        );
    } catch (reason) {
      setCreateError(
        reason instanceof Error ? reason.message : "Could not open chat.",
      );
    } finally {
      setCreating(undefined);
    }
  }

  useEffect(() => {
    if (!loading) return;
    const controller = new AbortController();
    listRequirementsTasks(projectId, controller.signal)
      .then((tickets) => {
        if (!controller.signal.aborted) setBoard({ status: "loaded", tickets });
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) {
          setBoard({ status: "error", message: error.message });
        }
      });
    return () => controller.abort();
  }, [loading, projectId]);

  return (
    <section aria-labelledby="ticket-board-heading" className="mt-8 grid gap-3">
      <h3 id="ticket-board-heading" className="text-base font-semibold">
        Ticket board
      </h3>
      {createError && (
        <p role="alert" className="agent-error">
          {createError}
        </p>
      )}
      {board.status === "loading" && (
        <p role="status" className="text-sm text-stone-600 dark:text-stone-400">
          Loading tickets…
        </p>
      )}
      {board.status === "error" && (
        <div className="space-y-2">
          <p role="alert" className="agent-error">
            {board.message}
          </p>
          <button
            type="button"
            className="agent-secondary"
            onClick={() => setBoard({ status: "loading" })}
          >
            Retry loading tickets
          </button>
        </div>
      )}
      {board.status === "loaded" && (
        <>
          {board.tickets.length === 0 && (
            <p className="text-sm text-stone-600 dark:text-stone-400">
              No tickets in this project yet.
            </p>
          )}
          <section
            aria-label="Ticket status columns"
            // biome-ignore lint/a11y/noNoninteractiveTabindex: Keyboard users need to focus the horizontal scroll area.
            tabIndex={0}
            className="grid auto-cols-[minmax(9rem,1fr)] grid-flow-col gap-3 overflow-x-auto rounded-xl pb-2 focus-visible:outline-2 focus-visible:outline-emerald-700 dark:focus-visible:outline-emerald-400"
          >
            {Object.entries(taskStatuses).map(([status, label]) => {
              const tickets = board.tickets.filter(
                (ticket) => ticket.status === status,
              );
              return (
                <section
                  key={status}
                  aria-labelledby={`ticket-status-${status}`}
                  className="min-w-0 rounded-xl border border-stone-200 bg-stone-50 p-3 dark:border-stone-800 dark:bg-stone-900/60"
                >
                  <h4
                    id={`ticket-status-${status}`}
                    className="text-sm font-semibold"
                  >
                    {label}
                  </h4>
                  {tickets.length > 0 ? (
                    <ul className="mt-3 grid gap-2">
                      {tickets.map((ticket) => (
                        <li
                          key={ticket.id}
                          className="grid min-w-0 gap-1 rounded-lg border border-stone-200 bg-white p-2.5 dark:border-stone-700 dark:bg-stone-950"
                        >
                          <button
                            data-ticket-detail-trigger={ticket.id}
                            type="button"
                            aria-haspopup="dialog"
                            className="group grid min-w-0 gap-1 rounded text-left focus-visible:outline-2 focus-visible:outline-emerald-700"
                            onClick={() => {
                              detailTriggerId.current = ticket.id;
                              setDetailId(ticket.id);
                              dialog.current?.showModal();
                            }}
                          >
                            <span className="flex items-center gap-1.5 font-mono text-xs text-stone-600 dark:text-stone-400">
                              <svg
                                role="img"
                                viewBox="0 0 16 16"
                                fill="none"
                                stroke="currentColor"
                                strokeWidth="1.3"
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                className="size-4 shrink-0"
                              >
                                <title>
                                  {ticketTypeLabels[ticket.ticket_type]}
                                </title>
                                <path d={ticketTypePaths[ticket.ticket_type]} />
                              </svg>
                              <span>#{ticket.id}</span>
                              {ticket.parent_task_id != null && (
                                <span>Parent #{ticket.parent_task_id}</span>
                              )}
                            </span>
                            <span className="text-sm font-medium wrap-anywhere group-hover:underline">
                              {ticket.title}
                            </span>
                          </button>
                          {Array.from(
                            new Set(
                              runs
                                .filter((run) => run.ticket_id === ticket.id)
                                .map((run) => run.agent),
                            ),
                          ).map((agent) => (
                            <span className="text-xs font-medium" key={agent}>
                              {
                                {
                                  coding: "Coding Agent",
                                  requirements: "Requirements Agent",
                                  technicalLead: "Technical Lead Agent",
                                }[agent]
                              }
                            </span>
                          ))}
                          {ticketActions(ticket).map((agent) => (
                            <button
                              key={agent}
                              type="button"
                              className="workflow-link justify-self-start text-xs"
                              disabled={creating !== undefined}
                              onClick={() => startChat(ticket.id, agent)}
                            >
                              {creating?.ticketId === ticket.id &&
                              creating.agent === agent
                                ? "Opening…"
                                : actionLabels[agent]}
                            </button>
                          ))}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    board.tickets.length > 0 && (
                      <p className="mt-3 text-xs text-stone-600 dark:text-stone-400">
                        No tickets
                      </p>
                    )
                  )}
                </section>
              );
            })}
          </section>
        </>
      )}
      <dialog
        ref={dialog}
        aria-labelledby="board-detail-heading"
        onClose={(event) => {
          if (event.currentTarget.open) return;
          setDetailId(undefined);
          event.currentTarget.parentElement
            ?.querySelector<HTMLButtonElement>(
              `[data-ticket-detail-trigger="${detailTriggerId.current}"]`,
            )
            ?.focus({ preventScroll: true });
        }}
        className="m-auto w-[min(40rem,calc(100%-2rem))] max-h-[90dvh] overflow-hidden rounded-2xl border border-stone-200 bg-white text-stone-950 shadow-xl backdrop:bg-black/45 open:flex open:flex-col dark:border-stone-700 dark:bg-stone-900 dark:text-stone-50"
      >
        <header className="flex shrink-0 items-center justify-between gap-3 border-b border-stone-200 px-4 py-3 dark:border-stone-700">
          <h2 id="board-detail-heading" className="font-semibold">
            Ticket details
          </h2>
          <button
            type="button"
            className="agent-secondary"
            onClick={() => dialog.current?.close()}
          >
            Close
          </button>
        </header>
        {detailId !== undefined && (
          <BoardTicketDetail
            key={`${projectId}-${detailId}`}
            projectId={projectId}
            ticketId={detailId}
            onOpenTask={setDetailId}
            onTaskUpdated={(task) => {
              setBoard((current) =>
                current.status === "loaded"
                  ? {
                      status: "loaded",
                      tickets: current.tickets.map((ticket) =>
                        ticket.id === task.id ? task : ticket,
                      ),
                    }
                  : current,
              );
            }}
          />
        )}
      </dialog>
    </section>
  );
}
