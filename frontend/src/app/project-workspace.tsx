"use client";

import { type SubmitEvent, useEffect, useRef, useState } from "react";
import {
  type ChatMessage,
  type CodingSession,
  createCodingSession,
  getCodingSession,
  listCodingSessions,
  type Project,
  retryCodingPublish,
  sendCodingMessage,
} from "@/services/api";

type WorkspaceProps = {
  project: Project;
  running: boolean;
  onRunningChange: (running: boolean) => void;
};

export function ProjectWorkspace({
  project,
  running,
  onRunningChange,
}: WorkspaceProps) {
  const [sessions, setSessions] = useState<CodingSession[]>([]);
  const [sessionId, setSessionId] = useState<number>();
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const projectName = `${project.owner}/${project.name}`;

  useEffect(() => {
    if (!loading) return;
    const controller = new AbortController();
    listCodingSessions(project.id, controller.signal)
      .then((saved) => {
        if (!controller.signal.aborted) {
          setSessions(saved);
          setSessionId(saved[0]?.id);
        }
      })
      .catch((reason: Error) => {
        if (!controller.signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [project.id, loading]);

  async function newSession() {
    setCreating(true);
    setError("");
    try {
      const session = await createCodingSession(project.id);
      setSessions((current) => [session, ...current]);
      setSessionId(session.id);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not create a session.",
      );
    } finally {
      setCreating(false);
    }
  }

  return (
    <>
      <section
        aria-labelledby="sessions-heading"
        className="border-b border-stone-200 bg-stone-50 p-4 md:col-start-1 md:row-start-2 md:border-r md:border-b-0 dark:border-stone-800 dark:bg-stone-900/60"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="sessions-heading" className="text-sm font-semibold">
            Sessions
          </h2>
          <button
            type="button"
            className="agent-secondary"
            disabled={loading || creating || running}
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
                  disabled={creating || running}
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
              disabled={running || creating}
              onClick={() => {
                setError("");
                setLoading(true);
              }}
            >
              Reload sessions
            </button>
          </div>
        )}
      </section>
      <section
        aria-label="Coding agent chat"
        className="flex min-h-136 min-w-0 flex-col md:col-start-2 md:row-span-2 md:row-start-1"
      >
        <header className="border-b border-stone-200 px-5 py-4 dark:border-stone-800">
          <h2 className="text-base font-semibold">Codex chat</h2>
          <p className="mt-1 font-mono text-xs wrap-anywhere text-stone-600 dark:text-stone-400">
            {projectName}
          </p>
        </header>
        {sessionId === undefined ? (
          <div className="agent-empty flex-1">
            <h3>{loading ? "Loading sessions…" : "Start a session"}</h3>
            {!loading && (
              <p>
                Create a session to ask Codex to implement a change in{" "}
                {projectName}.
              </p>
            )}
          </div>
        ) : (
          <Chat
            key={sessionId}
            projectId={project.id}
            sessionId={sessionId}
            savedSession={sessions.find((session) => session.id === sessionId)}
            running={running}
            onRunningChange={onRunningChange}
            onSessionUpdate={(updated) =>
              setSessions((current) =>
                current.map((session) =>
                  session.id === updated.id ? updated : session,
                ),
              )
            }
          />
        )}
      </section>
    </>
  );
}

function Chat({
  projectId,
  sessionId,
  savedSession,
  running,
  onRunningChange,
  onSessionUpdate,
}: {
  projectId: number;
  sessionId: number;
  savedSession: CodingSession | undefined;
  running: boolean;
  onRunningChange: (running: boolean) => void;
  onSessionUpdate: (session: CodingSession) => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [session, setSession] = useState(savedSession);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [sendError, setSendError] = useState("");
  const [publishing, setPublishing] = useState(false);
  const log = useRef<HTMLDivElement>(null);
  const canRetry = session?.can_retry_publishing === true;
  const readOnly = session?.read_only === true;
  const composerDisabled = loading || Boolean(loadError) || canRetry || running;

  useEffect(() => {
    if (!loading) return;
    const controller = new AbortController();
    getCodingSession(projectId, sessionId, controller.signal)
      .then((chat) => {
        if (!controller.signal.aborted) {
          setMessages(chat.messages);
          setSession(chat.session);
        }
      })
      .catch((reason: Error) => {
        if (!controller.signal.aborted) setLoadError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [projectId, sessionId, loading]);

  useEffect(() => {
    if ((messages.length > 0 || running) && log.current) {
      log.current.scrollTop = log.current.scrollHeight;
    }
  }, [messages.length, running]);

  async function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || composerDisabled || readOnly) return;

    onRunningChange(true);
    setSendError("");
    try {
      const chat = await sendCodingMessage(projectId, sessionId, message);
      setMessages(chat.messages);
      setSession(chat.session);
      onSessionUpdate(chat.session);
      if (!chat.session.read_only) setDraft("");
    } catch (reason) {
      setSendError(
        reason instanceof Error
          ? reason.message
          : "Could not send the message.",
      );
      setLoadError("");
      setLoading(true);
    } finally {
      onRunningChange(false);
    }
  }

  async function retryPublishing() {
    if (running || !canRetry) return;
    setPublishing(true);
    onRunningChange(true);
    setSendError("");
    try {
      const updated = await retryCodingPublish(projectId, sessionId);
      setSession(updated);
      onSessionUpdate(updated);
    } catch (reason) {
      setSendError(
        reason instanceof Error
          ? reason.message
          : "Could not retry publishing.",
      );
    } finally {
      setPublishing(false);
      onRunningChange(false);
    }
  }

  return (
    <>
      {(session?.task_branch ||
        session?.delivery_message ||
        session?.pr_url) && (
        <div className="space-y-2 border-b border-stone-200 px-5 py-3 text-sm dark:border-stone-800">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            {session.task_branch && (
              <code className="wrap-anywhere">{session.task_branch}</code>
            )}
            {session.pr_url && (
              <a
                href={session.pr_url}
                target="_blank"
                rel="noreferrer"
                className="font-semibold underline underline-offset-2"
              >
                View pull request
              </a>
            )}
          </div>
          {session.delivery_message && (
            <p role="status">{session.delivery_message}</p>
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
      )}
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
              onClick={() => {
                setLoading(true);
                setLoadError("");
              }}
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
              <p>Describe the change you want to make in this repository.</p>
            </div>
          )}
        {messages.map((message) => (
          <ChatBubble key={message.id} message={message} />
        ))}
        {running && !publishing && (
          <>
            <ChatBubble
              message={{ id: "pending", role: "user", text: draft.trim() }}
            />
            <p
              role="status"
              className="text-sm text-stone-500 dark:text-stone-400"
            >
              Codex is working…
            </p>
          </>
        )}
      </div>
      {sendError && (
        <p role="alert" className="agent-error mx-5 my-3">
          {sendError}
        </p>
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
              maxLength={12000}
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
