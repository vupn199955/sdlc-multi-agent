"use client";

import { type SubmitEvent, useEffect, useRef, useState } from "react";
import {
  applyRequirementsProposal,
  createRequirementsSession,
  getRequirementsChat,
  getRequirementsTask,
  listRequirementsSessions,
  listRequirementsTasks,
  type Project,
  type RequirementsChat,
  type RequirementsProposal,
  type RequirementsSession,
  type RequirementsTask,
  type RequirementsTaskSummary,
  sendRequirementsMessage,
  type TaskStatus,
  updateRequirementsStatus,
} from "@/services/api";
import { TaskMarkdown } from "./task-markdown";

const taskStatuses: Record<TaskStatus, string> = {
  analyzing: "Analyzing",
  backlog: "Backlog",
  todo: "To do",
  in_progress: "In progress",
  done: "Done",
};

function LoadError({ message, retry }: { message: string; retry: () => void }) {
  return (
    <div className="space-y-2 p-3">
      <p className="agent-error" role="alert">
        {message}
      </p>
      <button className="agent-secondary" type="button" onClick={retry}>
        Reload
      </button>
    </div>
  );
}

export function RequirementsWorkspace({
  project,
  running,
  onRunningChange,
}: {
  project: Project;
  running: boolean;
  onRunningChange: (running: boolean) => void;
}) {
  const projectId = project.id;
  const [sessions, setSessions] = useState<RequirementsSession[]>();
  const [sessionId, setSessionId] = useState<number>();
  const [chat, setChat] = useState<RequirementsChat>();
  const [sessionError, setSessionError] = useState("");
  const [chatError, setChatError] = useState("");
  const [sessionsVersion, setSessionsVersion] = useState(0);
  const [chatVersion, setChatVersion] = useState(0);
  const [tasks, setTasks] = useState<RequirementsTaskSummary[]>();
  const [taskId, setTaskId] = useState<number>();
  const [task, setTask] = useState<RequirementsTask>();
  const [tasksError, setTasksError] = useState("");
  const [taskError, setTaskError] = useState("");
  const [tasksVersion, setTasksVersion] = useState(0);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState<"create" | "send" | "apply" | "status">();
  const [actionError, setActionError] = useState("");
  const log = useRef<HTMLDivElement>(null);
  const currentChat = chat?.session.id === sessionId ? chat : undefined;
  const selectedTask = task?.id === taskId ? task : undefined;

  // biome-ignore lint/correctness/useExhaustiveDependencies: A reload increments the request version.
  useEffect(() => {
    const controller = new AbortController();
    listRequirementsSessions(projectId, controller.signal)
      .then((saved) => {
        if (controller.signal.aborted) return;
        setSessions(saved);
        setSessionId((current) => current ?? saved[0]?.id);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setSessionError(error.message);
      });
    return () => controller.abort();
  }, [projectId, sessionsVersion]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: A reload increments the request version.
  useEffect(() => {
    if (sessionId === undefined) return;
    const controller = new AbortController();
    getRequirementsChat(projectId, sessionId, controller.signal)
      .then((saved) => {
        if (controller.signal.aborted) return;
        setChat(saved);
        setSessions((current) =>
          current?.map((item) =>
            item.id === saved.session.id ? saved.session : item,
          ),
        );
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setChatError(error.message);
      });
    return () => controller.abort();
  }, [projectId, sessionId, chatVersion]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: A reload increments the request version.
  useEffect(() => {
    const controller = new AbortController();
    listRequirementsTasks(projectId, controller.signal)
      .then((saved) => {
        if (!controller.signal.aborted) setTasks(saved);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setTasksError(error.message);
      });
    return () => controller.abort();
  }, [projectId, tasksVersion]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: A reload increments the request version.
  useEffect(() => {
    if (taskId === undefined) return;
    const controller = new AbortController();
    getRequirementsTask(projectId, taskId, controller.signal)
      .then((saved) => {
        if (!controller.signal.aborted) setTask(saved);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setTaskError(error.message);
      });
    return () => controller.abort();
  }, [projectId, taskId, tasksVersion]);

  useEffect(() => {
    if ((currentChat?.turns.length || busy === "send") && log.current) {
      log.current.scrollTop = log.current.scrollHeight;
    }
  }, [currentChat?.turns.length, busy]);

  function selectSession(id: number) {
    if (id === sessionId) return;
    setSessionId(id);
    setChatError("");
    setActionError("");
    setDraft("");
  }

  function selectTask(id?: number) {
    setTaskId(id);
    setTaskError("");
  }

  function reloadChat() {
    setChatError("");
    setChatVersion((current) => current + 1);
  }

  function reloadTasks() {
    setTasksError("");
    setTaskError("");
    setTasksVersion((current) => current + 1);
  }

  async function runAction(
    action: NonNullable<typeof busy>,
    work: () => Promise<void>,
  ) {
    setBusy(action);
    onRunningChange(true);
    setActionError("");
    try {
      await work();
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : "The request failed. Try again.",
      );
      if (action === "send" || action === "apply") reloadChat();
      if (action === "status" || action === "apply") reloadTasks();
    } finally {
      setBusy(undefined);
      onRunningChange(false);
    }
  }

  function newSession() {
    void runAction("create", async () => {
      const created = await createRequirementsSession(projectId);
      setSessions((current) => [created, ...(current ?? [])]);
      selectSession(created.id);
    });
  }

  function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = draft.trim();
    if (
      running ||
      !currentChat ||
      sessionId === undefined ||
      !message ||
      (taskId !== undefined && !selectedTask)
    )
      return;
    void runAction("send", async () => {
      const saved = await sendRequirementsMessage(
        projectId,
        sessionId,
        message,
        taskId,
      );
      setChat(saved);
      setSessions((current) =>
        current?.map((item) => (item.id === sessionId ? saved.session : item)),
      );
      setDraft("");
    });
  }

  function apply(turnId: number) {
    if (sessionId === undefined || running) return;
    void runAction("apply", async () => {
      const saved = await applyRequirementsProposal(
        projectId,
        sessionId,
        turnId,
      );
      selectTask(saved.id);
      reloadTasks();
      reloadChat();
    });
  }

  function changeStatus(status: TaskStatus) {
    if (!selectedTask || selectedTask.status === status || running) return;
    void runAction("status", async () => {
      const updated = await updateRequirementsStatus(
        projectId,
        selectedTask,
        status,
      );
      setTask(updated);
      setTasks((current) =>
        current?.map((item) => (item.id === updated.id ? updated : item)),
      );
    });
  }

  const composerDisabled =
    running ||
    !currentChat ||
    Boolean(chatError) ||
    (taskId !== undefined && !selectedTask);

  return (
    <>
      <section
        aria-labelledby="requirements-sessions"
        className="border-b border-stone-200 bg-stone-50 p-4 md:col-start-1 md:row-start-2 md:border-r md:border-b-0 dark:border-stone-800 dark:bg-stone-900/60"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="requirements-sessions" className="text-sm font-semibold">
            Sessions
          </h2>
          <button
            className="agent-secondary"
            type="button"
            onClick={newSession}
            disabled={running || !sessions}
          >
            {busy === "create" ? "Creating…" : "+ New session"}
          </button>
        </div>
        {sessionError && (
          <LoadError
            message={sessionError}
            retry={() => {
              setSessionError("");
              setSessionsVersion((current) => current + 1);
            }}
          />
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
                disabled={running}
                aria-pressed={sessionId === item.id}
                onClick={() => selectSession(item.id)}
              >
                {item.title}
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section
        aria-label="Requirements Agent workspace"
        className="grid min-w-0 md:col-start-2 md:row-span-2 md:row-start-1 xl:grid-cols-[minmax(0,1fr)_minmax(17rem,0.75fr)]"
      >
        <div className="flex min-h-136 min-w-0 flex-col">
          <header className="border-b border-stone-200 px-5 py-4 dark:border-stone-800">
            <h2 className="text-base font-semibold">Chat</h2>
            <p className="mt-1 font-mono text-xs wrap-anywhere text-stone-600 dark:text-stone-400">
              {project.owner}/{project.name}
            </p>
          </header>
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
                <p>
                  Draft a task or choose one from the project’s task list to
                  review.
                </p>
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
                  <ProposalCard
                    proposal={turn.proposal}
                    disabled={running}
                    onApply={() => apply(turn.id)}
                    onOpen={selectTask}
                  />
                )}
              </article>
            ))}
            {busy === "send" && (
              <p role="status" className="text-sm">
                Codex is working…
              </p>
            )}
          </div>
          {actionError && (
            <p role="alert" className="agent-error px-5 pb-3">
              {actionError}
            </p>
          )}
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
        </div>
        <section
          aria-labelledby="requirements-tasks"
          className="min-w-0 border-t border-stone-200 p-4 xl:border-t-0 xl:border-l dark:border-stone-800"
        >
          <h2 id="requirements-tasks" className="text-base font-semibold">
            Tasks
          </h2>
          {tasksError && <LoadError message={tasksError} retry={reloadTasks} />}
          {!tasks && !tasksError && (
            <p role="status" className="mt-3 text-sm">
              Loading tasks…
            </p>
          )}
          {tasks?.length === 0 && (
            <p className="mt-3 text-sm text-stone-600 dark:text-stone-400">
              Applied proposals appear here.
            </p>
          )}
          <ul className="mt-3 grid max-h-56 gap-1 overflow-y-auto">
            {tasks?.map((item) => (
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
          {taskError && <LoadError message={taskError} retry={reloadTasks} />}
          {taskId !== undefined && !selectedTask && !taskError && (
            <p role="status" className="mt-3 text-sm">
              Loading task…
            </p>
          )}
          {selectedTask && (
            <TaskDetail
              key={selectedTask.id}
              task={selectedTask}
              disabled={running}
              onStatusChange={changeStatus}
            />
          )}
        </section>
      </section>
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
  onOpen: (taskId: number) => void;
}) {
  const savedId = proposal.applied_task_id;
  return (
    <section className="min-w-0 space-y-3 rounded-xl border border-emerald-200 px-4 py-3 dark:border-emerald-900">
      <p className="text-xs font-semibold">
        {proposal.operation === "create" ? "Proposed task" : "Proposed update"}{" "}
        · {taskStatuses[proposal.status]}
      </p>
      <h3 className="font-semibold wrap-anywhere">{proposal.title}</h3>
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
      {proposal.state === "superseded" && (
        <p className="text-sm">Replaced by a newer proposal</p>
      )}
      {savedId !== null && (
        <button
          type="button"
          className="agent-secondary"
          onClick={() => onOpen(savedId)}
          disabled={disabled}
        >
          View saved task
        </button>
      )}
    </section>
  );
}

function TaskDetail({
  task,
  disabled,
  onStatusChange,
}: {
  task: RequirementsTask;
  disabled: boolean;
  onStatusChange: (status: TaskStatus) => void;
}) {
  const [copyFeedback, setCopyFeedback] = useState("");

  async function copyMarkdown() {
    try {
      await navigator.clipboard.writeText(task.body_markdown);
      setCopyFeedback("Markdown copied");
    } catch {
      setCopyFeedback("Could not copy Markdown");
    }
  }

  return (
    <section className="mt-4 grid gap-3 border-t border-stone-200 pt-4 dark:border-stone-800">
      <h3 className="font-semibold wrap-anywhere">{task.title}</h3>
      <div className="grid gap-1">
        <label
          htmlFor="requirements-task-status"
          className="text-sm font-semibold"
        >
          Status
        </label>
        <select
          id="requirements-task-status"
          className="agent-field"
          value={task.status}
          disabled={disabled}
          onChange={(event) => onStatusChange(event.target.value as TaskStatus)}
        >
          {Object.entries(taskStatuses).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <TaskMarkdown>{task.body_markdown}</TaskMarkdown>
      <button
        type="button"
        className="agent-secondary w-fit"
        onClick={copyMarkdown}
      >
        Copy Markdown
      </button>
      <p role="status" className="text-xs">
        {copyFeedback}
      </p>
    </section>
  );
}
