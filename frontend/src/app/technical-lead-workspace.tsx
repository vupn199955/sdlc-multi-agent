"use client";

import { type SubmitEvent, useEffect, useRef, useState } from "react";
import {
  applyTechnicalReview,
  createTechnicalLeadSession,
  getRequirementsTask,
  getTechnicalLeadChat,
  listRequirementsTasks,
  listTechnicalLeadSessions,
  type Project,
  type RequirementsTask,
  type RequirementsTaskSummary,
  runTechnicalReview,
  selectTechnicalLeadStory,
  sendTechnicalLeadMessage,
  type TechnicalLeadChat,
  type TechnicalLeadSession,
  type TechnicalReview,
} from "@/services/api";
import { RunProgress, useChatRun } from "./chat-run";
import { reviewOutcomes, TaskDetail, taskLayers } from "./project-task-detail";
import { TaskMarkdown } from "./task-markdown";
import { LaneLink, WorkflowBoard } from "./workflow-board";
import { rememberSession } from "./workspace-navigation";
import { WorkspacePane } from "./workspace-pane";

export function TechnicalLeadWorkspace({
  project,
  initialSessionId,
}: {
  project: Project;
  initialSessionId?: number;
}) {
  const projectId = project.id;
  const [sessions, setSessions] = useState<TechnicalLeadSession[]>();
  const [stories, setStories] = useState<RequirementsTaskSummary[]>();
  const [sessionId, setSessionId] = useState<number | undefined>(
    initialSessionId,
  );
  const [chat, setChat] = useState<TechnicalLeadChat>();
  const [ticket, setTicket] = useState<RequirementsTask>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState<
    "create" | "load" | "send" | "review" | "apply" | "ticket"
  >();
  const [listError, setListError] = useState("");
  const [chatError, setChatError] = useState("");
  const [actionError, setActionError] = useState("");
  const [listVersion, setListVersion] = useState(0);
  const [chatVersion, setChatVersion] = useState(0);
  const log = useRef<HTMLDivElement>(null);
  const current = chat?.session.id === sessionId ? chat : undefined;
  const story = current?.story;
  const turns = current?.turns;

  const live = useChatRun(
    projectId,
    sessionId,
    current?.latest_run,
    reloadChat,
  );
  const running = Boolean(busy) || live.active;

  useEffect(() => {
    if (sessionId) rememberSession(projectId, "technicalLead", sessionId);
  }, [projectId, sessionId]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: Reloads increment the request version.
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      listTechnicalLeadSessions(projectId, controller.signal),
      listRequirementsTasks(projectId, controller.signal),
    ])
      .then(([saved, tasks]) => {
        if (controller.signal.aborted) return;
        setSessions(saved);
        setSessionId((id) => id ?? saved[0]?.id);
        setStories(tasks.filter((task) => task.parent_task_id === null));
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setListError(error.message);
      });
    return () => controller.abort();
  }, [projectId, listVersion]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: Reloads increment the request version.
  useEffect(() => {
    if (sessionId === undefined) return;
    const controller = new AbortController();
    getTechnicalLeadChat(projectId, sessionId, controller.signal)
      .then((saved) => {
        if (controller.signal.aborted) return;
        setChat(saved);
        setSessions((items) =>
          items?.map((item) =>
            item.id === saved.session.id ? saved.session : item,
          ),
        );
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setChatError(error.message);
      });
    return () => controller.abort();
  }, [projectId, sessionId, chatVersion]);

  useEffect(() => {
    if (
      (turns?.length || busy === "send" || busy === "review") &&
      log.current
    ) {
      log.current.scrollTop = log.current.scrollHeight;
    }
  }, [turns?.length, busy]);

  function chooseSession(id: number) {
    if (id === sessionId) return;
    setSessionId(id);
    setTicket(undefined);
    setMessage("");
    setChatError("");
    setActionError("");
  }

  function reloadChat() {
    setChatError("");
    setChatVersion((version) => version + 1);
  }

  async function runAction(
    action: NonNullable<typeof busy>,
    work: () => Promise<void>,
  ) {
    if (busy) return;
    setBusy(action);
    setActionError("");
    try {
      await work();
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : "The request failed. Try again.",
      );
      if (
        action === "load" ||
        action === "send" ||
        action === "review" ||
        action === "apply"
      )
        reloadChat();
    } finally {
      setBusy(undefined);
    }
  }

  function newSession() {
    void runAction("create", async () => {
      const created = await createTechnicalLeadSession(projectId);
      setSessions((items) => [created, ...(items ?? [])]);
      chooseSession(created.id);
    });
  }

  function loadStory(id: number) {
    if (sessionId === undefined || !id) return;
    void runAction("load", async () => {
      const saved = await selectTechnicalLeadStory(projectId, sessionId, id);
      setChat(saved);
      setTicket(undefined);
      setSessions((items) =>
        items?.map((item) => (item.id === sessionId ? saved.session : item)),
      );
    });
  }

  function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sessionId === undefined || !story || !message.trim()) return;
    void runAction("send", async () => {
      live.follow(
        await sendTechnicalLeadMessage(projectId, sessionId, message.trim()),
      );
      setMessage("");
    });
  }

  function review() {
    if (sessionId === undefined || !story) return;
    void runAction("review", async () => {
      live.follow(await runTechnicalReview(projectId, sessionId));
    });
  }

  function apply(turnId: number) {
    if (sessionId === undefined) return;
    void runAction("apply", async () => {
      await applyTechnicalReview(projectId, sessionId, turnId);
      setChat(await getTechnicalLeadChat(projectId, sessionId));
    });
  }

  function openTask(id: number) {
    if (id === story?.id) {
      setTicket(undefined);
      return;
    }
    void runAction("ticket", async () =>
      setTicket(await getRequirementsTask(projectId, id)),
    );
  }

  const detail = ticket ?? story;
  const locked = Boolean(turns?.length) || live.active;
  const reviews = (turns ?? [])
    .flatMap((turn) =>
      turn.review ? [{ id: turn.id, review: turn.review }] : [],
    )
    .reverse();
  const composerDisabled = running || !story || Boolean(chatError);

  return (
    <>
      <section
        aria-labelledby="technical-lead-sessions"
        className="min-w-0 border-y border-stone-200 p-4 md:col-start-1 md:row-start-2 md:border-b-0 dark:border-stone-800"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="technical-lead-sessions" className="text-sm font-semibold">
            Sessions
          </h2>
          <button
            type="button"
            className="agent-secondary"
            onClick={newSession}
            disabled={Boolean(busy) || !sessions}
          >
            {busy === "create" ? "Creating…" : "+ New session"}
          </button>
        </div>
        {listError && (
          <LoadError
            message={listError}
            retry={() => {
              setListError("");
              setListVersion((version) => version + 1);
            }}
          />
        )}
        {!sessions && !listError && (
          <p role="status" className="mt-3 text-sm">
            Loading sessions…
          </p>
        )}
        <ul className="mt-3 grid max-h-40 gap-1 overflow-y-auto md:max-h-96">
          {sessions?.map((item) => (
            <li key={item.id} className="min-w-0">
              <button
                type="button"
                className="agent-list-item grid gap-0.5 wrap-anywhere"
                disabled={Boolean(busy)}
                aria-pressed={sessionId === item.id}
                onClick={() => chooseSession(item.id)}
              >
                <span>
                  {stories?.find((candidate) => candidate.id === item.story_id)
                    ?.title ?? "New session"}
                </span>
                <span className="text-xs font-normal">Session #{item.id}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
      <WorkspacePane
        title="Technical Lead Agent"
        repository={`${project.owner}/${project.name}`}
        label="Technical Lead Agent workspace"
      >
        {actionError && (
          <p role="alert" className="agent-error mb-3">
            {actionError}
          </p>
        )}
        <WorkflowBoard
          contextLabel="Story"
          context={
            <>
              {sessionId === undefined && (
                <p className="workflow-hint">
                  Start a session to choose a story.
                </p>
              )}
              {current && stories && !locked && (
                <div className="workflow-card grid gap-1">
                  <label
                    htmlFor="technical-lead-story-select"
                    className="text-sm font-semibold"
                  >
                    Load a story
                  </label>
                  <select
                    id="technical-lead-story-select"
                    className="agent-field"
                    value={story?.id ?? ""}
                    disabled={running || !stories.length}
                    onChange={(event) => loadStory(Number(event.target.value))}
                  >
                    <option value="" disabled>
                      Select a saved story
                    </option>
                    {stories.map((item) => (
                      <option key={item.id} value={item.id}>
                        #{item.id} {item.title}
                      </option>
                    ))}
                  </select>
                  {stories.length === 0 && (
                    <p className="text-sm">
                      Save a story in the Requirements Agent first.
                    </p>
                  )}
                </div>
              )}
              {busy === "load" && (
                <p role="status" className="mt-3 text-sm">
                  Loading story…
                </p>
              )}
              {busy === "ticket" && (
                <p role="status" className="mt-3 text-sm">
                  Loading ticket…
                </p>
              )}
              {detail && (
                <div className="workflow-card">
                  <TaskDetail
                    key={detail.id}
                    task={detail}
                    disabled={running}
                    onOpenTask={openTask}
                  />
                </div>
              )}
            </>
          }
          outputLabel="Reviews"
          output={
            reviews.length ? (
              reviews.map((turn) => (
                <div
                  key={turn.id}
                  id={`review-${turn.id}`}
                  tabIndex={-1}
                  className="workflow-card"
                >
                  <ReviewCard
                    review={turn.review}
                    disabled={running}
                    onApply={() => apply(turn.id)}
                    onOpen={openTask}
                  />
                </div>
              ))
            ) : (
              <p className="workflow-hint">
                {chatError
                  ? "Could not load this session’s reviews."
                  : sessionId !== undefined && !current
                    ? "Loading reviews…"
                    : "Run a technical review to see its outcome and draft tickets."}
              </p>
            )
          }
        >
          <div className="flex justify-end border-b border-stone-200 px-4 py-3 dark:border-stone-800">
            <button
              type="button"
              className="agent-secondary"
              disabled={composerDisabled}
              onClick={review}
            >
              {busy === "review" ? "Reviewing…" : "Run technical review"}
            </button>
          </div>
          {chatError && <LoadError message={chatError} retry={reloadChat} />}
          <div
            ref={log}
            role="log"
            aria-label="Session messages"
            className="flex min-h-72 max-h-[65dvh] flex-1 flex-col gap-4 overflow-y-auto px-5 py-5"
          >
            {sessionId === undefined && sessions && (
              <p className="text-sm">
                Start a session to review a saved story.
              </p>
            )}
            {sessionId !== undefined && !current && !chatError && (
              <p role="status" className="text-sm">
                Loading conversation…
              </p>
            )}
            {current && !story && (
              <p className="text-sm">
                Choose a story to start the discussion.{" "}
                <LaneLink lane="context">Open Story</LaneLink>
              </p>
            )}
            {story && !turns?.length && !live.active && (
              <p className="text-sm">
                Ask about the story or run a technical review.
              </p>
            )}
            {turns?.map((turn) => (
              <article key={turn.id} className="grid min-w-0 gap-3">
                <p className="max-w-[90%] justify-self-end rounded-xl bg-emerald-50 px-4 py-3 text-sm whitespace-pre-wrap wrap-anywhere dark:bg-emerald-950">
                  {turn.message}
                </p>
                {turn.reply_markdown && (
                  <div className="rounded-xl border border-stone-200 px-4 py-3 dark:border-stone-800">
                    <TaskMarkdown>{turn.reply_markdown}</TaskMarkdown>
                  </div>
                )}
                {turn.error && <p className="agent-error">{turn.error}</p>}
                {!turn.error && !turn.reply_markdown && (
                  <p className="text-sm">No reply recorded yet.</p>
                )}
                {turn.review && (
                  <LaneLink lane="output" targetId={`review-${turn.id}`}>
                    View review
                  </LaneLink>
                )}
              </article>
            ))}
            {(live.active ||
              !current?.turns.some(
                (turn) => turn.id === live.run?.turn_id && turn.error,
              )) && <RunProgress live={live} />}
          </div>
          <form
            onSubmit={send}
            className="grid gap-2 border-t border-stone-200 p-4 dark:border-stone-800"
          >
            <label
              htmlFor="technical-lead-message"
              className="text-sm font-semibold"
            >
              Message
            </label>
            <textarea
              id="technical-lead-message"
              rows={3}
              maxLength={12000}
              className="agent-field"
              value={message}
              disabled={composerDisabled}
              onChange={(event) => setMessage(event.target.value)}
            />
            <button
              type="submit"
              className="agent-primary justify-self-end"
              disabled={composerDisabled || !message.trim()}
            >
              Send message
            </button>
          </form>
        </WorkflowBoard>
      </WorkspacePane>
    </>
  );
}

function LoadError({ message, retry }: { message: string; retry: () => void }) {
  return (
    <div className="space-y-2 p-3">
      <p role="alert" className="agent-error">
        {message}
      </p>
      <button type="button" className="agent-secondary" onClick={retry}>
        Reload
      </button>
    </div>
  );
}

function ReviewCard({
  review,
  disabled,
  onApply,
  onOpen,
}: {
  review: TechnicalReview;
  disabled: boolean;
  onApply: () => void;
  onOpen: (id: number) => void;
}) {
  return (
    <section className="grid min-w-0 gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="workflow-state" data-state={review.outcome}>
          {reviewOutcomes[review.outcome]}
        </span>
        <h3 className="text-sm font-semibold">
          {review.state === "applied"
            ? "Review applied"
            : review.state === "superseded"
              ? "Superseded review"
              : "Technical review draft"}
        </h3>
      </div>
      <div className="space-y-1">
        <h4 className="text-xs font-semibold">Story comment</h4>
        <TaskMarkdown>{review.comment_markdown}</TaskMarkdown>
      </div>
      {review.tickets.map((draft) => (
        <article
          key={draft.layer}
          className="grid gap-2 border-t border-stone-200 pt-3 dark:border-stone-800"
        >
          <p className="text-xs font-semibold">
            {taskLayers[draft.layer]} ticket
          </p>
          <h4 className="font-semibold wrap-anywhere">{draft.title}</h4>
          <TaskMarkdown>{draft.body_markdown}</TaskMarkdown>
        </article>
      ))}
      {review.state === "pending" && (
        <button
          type="button"
          className="agent-primary justify-self-start"
          disabled={disabled}
          onClick={onApply}
        >
          Apply review
        </button>
      )}
      {review.applied?.tickets.map((saved) => (
        <LaneLink
          key={saved.id}
          lane="context"
          disabled={disabled}
          onClick={() => onOpen(saved.id)}
        >
          View ticket #{saved.id}
        </LaneLink>
      ))}
      {review.applied?.existing_tickets.map((saved) => (
        <LaneLink
          key={saved.id}
          lane="context"
          disabled={disabled}
          onClick={() => onOpen(saved.id)}
        >
          View existing ticket #{saved.id}
        </LaneLink>
      ))}
    </section>
  );
}
