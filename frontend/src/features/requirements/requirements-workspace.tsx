"use client";

import type { Project } from "@/features/projects/api";
import type { RequirementsProposal } from "@/features/requirements/api";
import { RunProgress } from "@/features/runs/chat-run";
import {
  TaskDetail,
  taskStatuses,
  ticketTypeLabels,
} from "@/features/tickets/project-task-detail";
import { LoadError } from "@/shared/ui/load-error";
import { TaskMarkdown } from "@/shared/ui/task-markdown";
import { LaneLink, WorkflowBoard } from "@/shared/ui/workflow-board";
import { WorkspacePane } from "@/shared/ui/workspace-pane";
import { useRequirementsWorkspace } from "./use-requirements-workspace";

export function RequirementsWorkspace({
  project,
  initialSessionId,
  initialTaskId,
}: {
  project: Project;
  initialSessionId?: number;
  initialTaskId?: number;
}) {
  const {
    sessions,
    sessionId,
    sessionError,
    chatError,
    stories,
    taskId,
    tasksError,
    taskError,
    draft,
    setDraft,
    busy,
    actionError,
    log,
    currentChat,
    selectedTask,
    live,
    running,
    selectSession,
    selectTask,
    reloadChat,
    reloadTasks,
    reloadSessions,
    newSession,
    send,
    apply,
    changeStatus,
    proposals,
    composerDisabled,
  } = useRequirementsWorkspace(project.id, initialSessionId, initialTaskId);

  return (
    <>
      <section
        aria-labelledby="requirements-sessions"
        className="min-w-0 border-y border-stone-200 p-4 md:col-start-1 md:row-start-2 md:border-b-0 dark:border-stone-800"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="requirements-sessions" className="text-sm font-semibold">
            Sessions
          </h2>
          <button
            className="agent-secondary"
            type="button"
            onClick={newSession}
            disabled={Boolean(busy) || !sessions}
          >
            {busy === "create" ? "Creating…" : "+ New session"}
          </button>
        </div>
        {sessionError && (
          <LoadError message={sessionError} retry={reloadSessions} />
        )}
        {!sessions && !sessionError && (
          <p role="status" className="mt-3 text-sm">
            Loading sessions…
          </p>
        )}
        <ul className="mt-3 grid max-h-40 gap-1 overflow-y-auto md:max-h-96">
          {sessions?.map((item) => (
            <li key={item.id} className="min-w-0">
              <button
                type="button"
                title={item.title}
                className="agent-list-item truncate"
                disabled={Boolean(busy)}
                aria-pressed={sessionId === item.id}
                onClick={() => selectSession(item.id)}
              >
                {item.title}
              </button>
            </li>
          ))}
        </ul>
      </section>
      <WorkspacePane
        title="Requirements Agent"
        repository={`${project.owner}/${project.name}`}
        label="Requirements Agent workspace"
      >
        {actionError && (
          <p role="alert" className="agent-error mb-3">
            {actionError}
          </p>
        )}
        <WorkflowBoard
          contextLabel="User stories"
          context={
            <>
              <div className="workflow-card">
                {tasksError && (
                  <LoadError message={tasksError} retry={reloadTasks} />
                )}
                {!stories && !tasksError && (
                  <p role="status" className="mt-3 text-sm">
                    Loading user stories…
                  </p>
                )}
                {stories?.length === 0 && (
                  <p className="mt-3 text-sm text-stone-600 dark:text-stone-400">
                    Saved user stories appear here.
                  </p>
                )}
                <ul className="grid max-h-56 gap-1 overflow-y-auto">
                  {stories?.map((item) => (
                    <li key={item.id} className="min-w-0">
                      <button
                        type="button"
                        className="agent-list-item grid gap-1 wrap-anywhere"
                        aria-pressed={taskId === item.id}
                        disabled={running}
                        onClick={() => selectTask(item.id)}
                      >
                        <span>{item.title}</span>
                        <span className="text-xs font-normal">
                          {taskStatuses[item.status]}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
              <div
                id="requirements-detail"
                tabIndex={-1}
                className="focus-visible:outline-2 focus-visible:outline-emerald-600"
              >
                {taskError && (
                  <LoadError message={taskError} retry={reloadTasks} />
                )}
                {taskId !== undefined && !selectedTask && !taskError && (
                  <p role="status" className="mt-3 text-sm">
                    Loading task…
                  </p>
                )}
                {selectedTask && (
                  <div className="workflow-card">
                    <TaskDetail
                      key={selectedTask.id}
                      task={selectedTask}
                      disabled={running}
                      onStatusChange={changeStatus}
                    />
                  </div>
                )}
              </div>
            </>
          }
          outputLabel="Proposals"
          output={
            proposals.length ? (
              proposals.map((turn) => (
                <div
                  key={turn.id}
                  id={`proposal-${turn.id}`}
                  tabIndex={-1}
                  className="workflow-card"
                >
                  <ProposalCard
                    proposal={turn.proposal}
                    disabled={running}
                    onApply={() => apply(turn.id)}
                    onOpen={
                      stories?.some(
                        ({ id }) => id === turn.proposal.applied_task_id,
                      )
                        ? selectTask
                        : undefined
                    }
                  />
                </div>
              ))
            ) : (
              <p className="workflow-hint">
                {chatError
                  ? "Could not load this session’s proposals."
                  : sessionId !== undefined && !currentChat
                    ? "Loading proposals…"
                    : "Task proposals appear here after the agent drafts one."}
              </p>
            )
          }
        >
          <div
            ref={log}
            role="log"
            aria-label="Session messages"
            className="flex min-h-72 max-h-[65dvh] flex-1 flex-col gap-4 overflow-y-auto px-5 py-5"
          >
            {chatError && <LoadError message={chatError} retry={reloadChat} />}
            {sessionId !== undefined && !currentChat && !chatError && (
              <p role="status" className="text-sm">
                Loading conversation…
              </p>
            )}
            {sessionId === undefined && sessions && (
              <div className="agent-empty flex-1">
                <h3>Start a session</h3>
                <p>Draft a task or choose a user story to review.</p>
              </div>
            )}
            {currentChat?.turns.map((turn) => (
              <article className="grid min-w-0 gap-3" key={turn.id}>
                <div className="max-w-[90%] justify-self-end rounded-xl bg-emerald-50 px-4 py-3 text-sm whitespace-pre-wrap wrap-anywhere dark:bg-emerald-950">
                  <p className="mb-1 text-xs font-semibold">You</p>
                  {turn.message}
                </div>
                {turn.reply_markdown && (
                  <div className="min-w-0 rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 dark:border-stone-800 dark:bg-stone-900">
                    <p className="mb-2 text-xs font-semibold">
                      Requirements Agent
                    </p>
                    <TaskMarkdown>{turn.reply_markdown}</TaskMarkdown>
                  </div>
                )}
                {turn.error && <p className="agent-error">{turn.error}</p>}
                {!turn.error && !turn.reply_markdown && (
                  <p className="text-sm text-stone-600 dark:text-stone-400">
                    No reply recorded yet.
                  </p>
                )}
                {turn.proposal && (
                  <LaneLink lane="output" targetId={`proposal-${turn.id}`}>
                    View proposal
                  </LaneLink>
                )}
              </article>
            ))}
            {(live.active ||
              !currentChat?.turns.some(
                (turn) => turn.id === live.run?.turn_id && turn.error,
              )) && <RunProgress live={live} />}
          </div>
          {sessionId !== undefined && (
            <form
              onSubmit={send}
              aria-busy={busy === "send"}
              className="grid gap-2 border-t border-stone-200 p-4 dark:border-stone-800"
            >
              {selectedTask && (
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="wrap-anywhere">
                    Selected task <strong>{selectedTask.title}</strong>
                  </span>
                  <button
                    type="button"
                    className="agent-secondary shrink-0"
                    onClick={() => selectTask()}
                    disabled={running}
                  >
                    Clear
                  </button>
                </div>
              )}
              {taskId !== undefined && !selectedTask && (
                <button
                  type="button"
                  className="agent-secondary w-fit"
                  onClick={() => selectTask()}
                  disabled={running}
                >
                  Clear task selection
                </button>
              )}
              <label
                htmlFor="requirements-message"
                className="text-sm font-semibold"
              >
                Message Requirements Agent
              </label>
              <textarea
                id="requirements-message"
                className="agent-field min-h-20 resize-y"
                required
                rows={2}
                maxLength={12000}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                disabled={composerDisabled}
                placeholder={
                  selectedTask
                    ? "What would you like to review or update?"
                    : "Describe the task you want to draft…"
                }
              />
              <button
                type="submit"
                className="agent-primary justify-self-end"
                disabled={composerDisabled || !draft.trim()}
              >
                {busy === "send" ? "Working…" : "Send message"}
              </button>
            </form>
          )}
        </WorkflowBoard>
      </WorkspacePane>
    </>
  );
}

function ProposalCard({
  proposal,
  disabled,
  onApply,
  onOpen,
}: {
  proposal: RequirementsProposal;
  disabled: boolean;
  onApply: () => void;
  onOpen?: (taskId: number) => void;
}) {
  const savedId = proposal.applied_task_id;
  return (
    <section className="grid min-w-0 gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="workflow-state" data-state={proposal.state}>
          {proposal.state === "pending" ? "Draft" : proposal.state}
        </span>
        <span className="text-xs text-stone-600 dark:text-stone-400">
          {proposal.operation === "create"
            ? "Proposed task"
            : "Proposed update"}
        </span>
      </div>
      <h3 className="text-base font-semibold wrap-anywhere">
        {proposal.title}
      </h3>
      <p className="text-xs text-stone-600 dark:text-stone-400">
        {taskStatuses[proposal.status]}
        {proposal.ticket_type && ` · ${ticketTypeLabels[proposal.ticket_type]}`}
      </p>
      <TaskMarkdown>{proposal.body_markdown}</TaskMarkdown>
      {proposal.state === "pending" && (
        <button
          type="button"
          className="agent-primary"
          onClick={onApply}
          disabled={disabled}
        >
          Apply
        </button>
      )}
      {savedId !== null && onOpen && (
        <LaneLink
          lane="context"
          targetId="requirements-detail"
          disabled={disabled}
          onClick={() => onOpen(savedId)}
        >
          View saved task
        </LaneLink>
      )}
    </section>
  );
}
