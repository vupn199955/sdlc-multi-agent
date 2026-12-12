"use client";

import type { Project } from "@/features/projects/api";
import { RunProgress } from "@/features/runs/chat-run";
import type { TechnicalReview } from "@/features/technical-lead/api";
import {
  reviewOutcomes,
  TaskDetail,
  taskLayers,
} from "@/features/tickets/project-task-detail";
import { LoadError } from "@/shared/ui/load-error";
import { TaskMarkdown } from "@/shared/ui/task-markdown";
import { LaneLink, WorkflowBoard } from "@/shared/ui/workflow-board";
import { WorkspacePane } from "@/shared/ui/workspace-pane";
import { useTechnicalLeadWorkspace } from "./use-technical-lead-workspace";

export function TechnicalLeadWorkspace({
  project,
  initialSessionId,
}: {
  project: Project;
  initialSessionId?: number;
}) {
  const {
    sessions,
    stories,
    sessionId,
    message,
    setMessage,
    busy,
    listError,
    chatError,
    actionError,
    log,
    current,
    story,
    turns,
    live,
    running,
    chooseSession,
    reloadChat,
    reloadSessions,
    newSession,
    loadStory,
    send,
    review,
    apply,
    openTask,
    detail,
    locked,
    reviews,
    composerDisabled,
  } = useTechnicalLeadWorkspace(project.id, initialSessionId);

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
        {listError && <LoadError message={listError} retry={reloadSessions} />}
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
