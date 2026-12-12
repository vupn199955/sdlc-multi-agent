"use client";

import { useId, useState } from "react";
import type {
  RequirementsTask,
  ReviewOutcome,
  TaskLayer,
  TaskStatus,
  TicketType,
} from "@/features/tickets/api";
import { TaskMarkdown } from "@/shared/ui/task-markdown";

export const taskStatuses: Record<TaskStatus, string> = {
  analyzing: "Analyzing",
  backlog: "Backlog",
  todo: "To do",
  in_progress: "In progress",
  done: "Done",
};

export const ticketTypeLabels: Record<TicketType, string> = {
  story: "User story",
  task: "Task",
  bug: "Bug",
};

export const taskLayers: Record<TaskLayer, string> = {
  frontend: "Frontend",
  backend: "Backend",
};

export const reviewOutcomes: Record<ReviewOutcome, string> = {
  blocked: "Blocked",
  ready: "Ready",
};

export function TaskDetail({
  task,
  disabled,
  onOpenTask,
  onStatusChange,
}: {
  task: RequirementsTask;
  disabled: boolean;
  onOpenTask?: (taskId: number) => void;
  onStatusChange?: (status: TaskStatus) => void;
}) {
  const [copyFeedback, setCopyFeedback] = useState("");
  const statusId = useId();
  const parentId = task.parent_task_id;

  async function copyMarkdown() {
    const text =
      parentId === null
        ? task.body_markdown
        : `# ${task.title}\n\nParent story #${parentId}\n\n${task.body_markdown}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopyFeedback(
        parentId === null ? "Markdown copied" : "Implementation brief copied",
      );
    } catch {
      setCopyFeedback("Could not copy to the clipboard");
    }
  }

  return (
    <section className="grid gap-3">
      <div className="space-y-1">
        <h3 className="font-semibold wrap-anywhere">{task.title}</h3>
        <p className="text-xs text-stone-600 dark:text-stone-400">
          #{task.id} · {ticketTypeLabels[task.ticket_type]}
          {task.layer && ` · ${taskLayers[task.layer]}`}
          {!onStatusChange && ` · ${taskStatuses[task.status]}`}
        </p>
      </div>
      {parentId !== null && onOpenTask && (
        <button
          type="button"
          className="agent-secondary w-fit"
          disabled={disabled}
          onClick={() => onOpenTask(parentId)}
        >
          View parent story #{parentId}
        </button>
      )}
      {onStatusChange && (
        <div className="grid gap-1">
          <label htmlFor={statusId} className="text-sm font-semibold">
            Status
          </label>
          <select
            id={statusId}
            className="agent-field"
            value={task.status}
            disabled={disabled}
            onChange={(event) =>
              onStatusChange(event.target.value as TaskStatus)
            }
          >
            {Object.entries(taskStatuses).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      )}
      <TaskMarkdown>{task.body_markdown}</TaskMarkdown>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="agent-secondary"
          onClick={copyMarkdown}
        >
          {parentId === null ? "Copy Markdown" : "Copy implementation brief"}
        </button>
        <p role="status" className="text-xs">
          {copyFeedback}
        </p>
      </div>
      {task.children.length > 0 && onOpenTask && (
        <div className="grid gap-1 border-t border-stone-200 pt-3 dark:border-stone-800">
          <h4 className="text-sm font-semibold">Implementation tickets</h4>
          <ul>
            {task.children.map((child) => (
              <li key={child.id}>
                <button
                  type="button"
                  className="agent-list-item wrap-anywhere"
                  disabled={disabled}
                  onClick={() => onOpenTask(child.id)}
                >
                  {child.layer && `${taskLayers[child.layer]} · `}#{child.id}{" "}
                  {child.title}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {(task.ticket_type === "story" || task.comments.length > 0) && (
        <div className="grid gap-2 border-t border-stone-200 pt-3 dark:border-stone-800">
          <h4 className="text-sm font-semibold">Technical Lead comments</h4>
          {task.comments.length === 0 && (
            <p className="text-sm">No review comments yet</p>
          )}
          {task.comments.map((comment) => (
            <article
              key={comment.id}
              className="grid gap-2 rounded-lg bg-stone-50 p-3 dark:bg-stone-900"
            >
              <p className="text-xs font-semibold">
                {reviewOutcomes[comment.outcome]} ·{" "}
                <time dateTime={comment.created_at}>
                  {new Date(comment.created_at).toLocaleString()}
                </time>
              </p>
              <TaskMarkdown>{comment.body_markdown}</TaskMarkdown>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
