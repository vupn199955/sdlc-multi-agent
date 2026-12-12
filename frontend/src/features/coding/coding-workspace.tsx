"use client";

import type { ChatMessage } from "@/features/coding/api";
import type { Project } from "@/features/projects/api";
import { RunProgress } from "@/features/runs/chat-run";
import { LaneLink, WorkflowBoard } from "@/shared/ui/workflow-board";
import { WorkspacePane } from "@/shared/ui/workspace-pane";
import type { CodingChatInput } from "./use-coding-chat";
import { useCodingChat } from "./use-coding-chat";
import { useCodingSessions } from "./use-coding-sessions";

type WorkspaceProps = {
  project: Project;
  initialSessionId?: number;
};

export function CodingWorkspace({ project, initialSessionId }: WorkspaceProps) {
  const {
    sessions,
    updateSession,
    sessionId,
    setSessionId,
    loading,
    reloadSessions,
    creating,
    error,
    newSession,
  } = useCodingSessions(project.id, initialSessionId);

  const projectName = `${project.owner}/${project.name}`;
  return (
    <>
      <section
        aria-labelledby="sessions-heading"
        className="min-w-0 border-y border-stone-200 p-4 md:col-start-1 md:row-start-2 md:border-b-0 dark:border-stone-800"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="sessions-heading" className="text-sm font-semibold">
            Sessions
          </h2>
          <button
            type="button"
            className="agent-secondary"
            disabled={loading || creating}
            onClick={newSession}
          >
            {creating ? "Creating…" : "+ New session"}
          </button>
        </div>
        {loading ? (
          <p
            role="status"
            className="mt-3 text-sm text-stone-500 dark:text-stone-400"
          >
            Loading sessions…
          </p>
        ) : (
          <ul className="mt-3 grid max-h-40 gap-1 overflow-y-auto md:max-h-96">
            {sessions.map((session) => (
              <li key={session.id} className="min-w-0">
                <button
                  type="button"
                  title={session.title}
                  aria-pressed={sessionId === session.id}
                  disabled={creating}
                  className="w-full truncate rounded-lg px-3 py-2 text-left text-sm hover:bg-stone-200/60 aria-pressed:bg-emerald-100 aria-pressed:font-semibold aria-pressed:text-emerald-950 dark:hover:bg-stone-800 dark:aria-pressed:bg-emerald-950 dark:aria-pressed:text-emerald-100"
                  onClick={() => setSessionId(session.id)}
                >
                  {session.title}
                </button>
              </li>
            ))}
          </ul>
        )}
        {error && (
          <div className="mt-3 space-y-2">
            <p className="agent-error" role="alert">
              {error}
            </p>
            <button
              type="button"
              className="agent-secondary"
              disabled={creating}
              onClick={reloadSessions}
            >
              Reload sessions
            </button>
          </div>
        )}
      </section>
      <WorkspacePane
        title="Coding Agent"
        label="Coding Agent workspace"
        repository={projectName}
      >
        {loading ? (
          <p className="workflow-hint" role="status">
            Loading sessions…
          </p>
        ) : (
          <Chat
            key={sessionId}
            projectName={projectName}
            projectId={project.id}
            sessionId={sessionId}
            savedSession={sessions.find((session) => session.id === sessionId)}
            onSessionUpdate={updateSession}
          />
        )}
      </WorkspacePane>
    </>
  );
}

function Chat({
  projectName,
  ...input
}: CodingChatInput & { projectName: string }) {
  const {
    messages,
    session,
    draft,
    setDraft,
    loading,
    loadError,
    sendError,
    publishError,
    publishing,
    live,
    running,
    log,
    canRetry,
    readOnly,
    composerDisabled,
    send,
    reloadChat,
    retryPublishing,
  } = useCodingChat(input);

  const { sessionId } = input;
  return (
    <WorkflowBoard
      contextLabel="Session"
      context={
        session ? (
          <dl className="workflow-card">
            <div>
              <dt className="text-xs text-stone-500 dark:text-stone-400">
                Active session
              </dt>
              <dd className="mt-1 font-semibold">{session.title}</dd>
            </div>
            <div>
              <dt className="text-xs text-stone-500 dark:text-stone-400">
                Repository
              </dt>
              <dd className="mt-1 font-mono text-xs">{projectName}</dd>
            </div>
            {session.ticket_id && (
              <div>
                <dt className="text-xs text-stone-500 dark:text-stone-400">
                  Linked ticket
                </dt>
                <dd>#{session.ticket_id}</dd>
              </div>
            )}
            {session.task_branch && (
              <div>
                <dt className="text-xs text-stone-500 dark:text-stone-400">
                  Branch
                </dt>
                <dd className="mt-1 font-mono text-xs">
                  {session.task_branch}
                </dd>
              </div>
            )}
          </dl>
        ) : (
          <p className="workflow-hint">Start a session to see its details.</p>
        )
      }
      outputLabel="Delivery"
      output={
        session ? (
          <div className="workflow-card">
            <p className="workflow-state" data-state={session.delivery_status}>
              {(live.active
                ? (live.preview?.status ?? live.run?.status)
                : session.delivery_status
              )?.replaceAll("_", " ") || "Awaiting delivery"}
            </p>
            {!live.active && session.delivery_message && (
              <p role="status">{session.delivery_message}</p>
            )}
            {session.pr_url && (
              <a
                className="workflow-link block"
                href={session.pr_url}
                target="_blank"
                rel="noreferrer"
              >
                View pull request <span aria-hidden="true">↗</span>
              </a>
            )}
            {publishError && (
              <p role="alert" className="agent-error">
                {publishError}
              </p>
            )}
            {canRetry && (
              <button
                type="button"
                className="agent-secondary"
                onClick={retryPublishing}
                disabled={running}
              >
                {publishing ? "Publishing…" : "Retry publishing"}
              </button>
            )}
          </div>
        ) : (
          <p className="workflow-hint">
            Delivery updates appear here when a session has work to publish.
          </p>
        )
      }
    >
      {sessionId === undefined ? (
        <div className="agent-empty flex-1">
          <h3>Start a session</h3>
          <p>
            Create a session to ask Codex to implement a change in {projectName}
            .
          </p>
        </div>
      ) : (
        <>
          <div
            ref={log}
            role="log"
            aria-label="Session messages"
            className="flex min-h-72 max-h-[65dvh] flex-1 flex-col gap-5 overflow-y-auto px-5 py-6"
          >
            {loading && (
              <p
                role="status"
                className="text-sm text-stone-500 dark:text-stone-400"
              >
                Loading conversation…
              </p>
            )}
            {loadError && (
              <div className="space-y-2">
                <p role="alert" className="agent-error">
                  {loadError}
                </p>
                <button
                  type="button"
                  className="agent-secondary"
                  onClick={reloadChat}
                >
                  Retry loading conversation
                </button>
              </div>
            )}
            {!loading &&
              !loadError &&
              messages.length === 0 &&
              !running &&
              !readOnly && (
                <div className="agent-empty flex-1">
                  <h3>What should Codex build?</h3>
                  <p>
                    Describe the change you want to make in this repository.
                  </p>
                </div>
              )}
            {messages.map((message) => (
              <ChatBubble key={message.id} message={message} />
            ))}
            <RunProgress live={live} />
          </div>
          {sendError && (
            <p role="alert" className="agent-error mx-5 my-3">
              {sendError}
            </p>
          )}
          {(canRetry || readOnly) && (
            <div className="border-t border-stone-200 px-4 py-3 dark:border-stone-800">
              <LaneLink lane="output">View delivery details</LaneLink>
            </div>
          )}
          {!readOnly && (
            <form
              onSubmit={send}
              aria-busy={running}
              className="mt-auto border-t border-stone-200 px-5 py-4 dark:border-stone-800"
            >
              <label
                htmlFor="coding-prompt"
                className="mb-2 block text-sm font-semibold"
              >
                Message Codex
              </label>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                <textarea
                  id="coding-prompt"
                  className="agent-field min-h-20 resize-y"
                  placeholder="Describe what you want to implement…"
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  maxLength={session?.ticket_id ? 50000 : 12000}
                  rows={2}
                  required
                  disabled={composerDisabled}
                />
                <button
                  className="agent-primary shrink-0"
                  type="submit"
                  disabled={composerDisabled || !draft.trim()}
                >
                  {running ? "Working…" : "Send message"}
                </button>
              </div>
            </form>
          )}
        </>
      )}
    </WorkflowBoard>
  );
}

function ChatBubble({ message }: { message: ChatMessage }) {
  if (message.role === "status") {
    return (
      <p className="text-sm text-stone-500 dark:text-stone-400">
        {message.text}
      </p>
    );
  }

  const user = message.role === "user";
  return (
    <article
      className={
        user
          ? "w-fit max-w-[90%] self-end rounded-2xl rounded-br-sm bg-emerald-50 px-4 py-3 dark:bg-emerald-950"
          : "w-full self-start rounded-2xl rounded-bl-sm border border-stone-200 bg-stone-50 px-4 py-3 dark:border-stone-800 dark:bg-stone-900"
      }
    >
      <h3 className="mb-1 text-xs font-semibold text-stone-600 dark:text-stone-400">
        {user ? "You" : "Codex"}
      </h3>
      <p className="text-sm leading-relaxed wrap-anywhere whitespace-pre-wrap">
        {message.text}
      </p>
    </article>
  );
}
