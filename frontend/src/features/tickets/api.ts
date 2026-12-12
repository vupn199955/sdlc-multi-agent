import { request } from "@/lib/http";
export type TaskStatus =
  | "analyzing"
  | "backlog"
  | "todo"
  | "in_progress"
  | "done";

export type TicketType = "story" | "task" | "bug";
export type TaskLayer = "frontend" | "backend";
export type ReviewOutcome = "blocked" | "ready";

export type RequirementsTaskSummary = {
  id: number;
  title: string;
  status: TaskStatus;
  ticket_type: TicketType;
  parent_task_id: number | null;
  layer: TaskLayer | null;
};

export type TaskComment = {
  id: number;
  outcome: ReviewOutcome;
  body_markdown: string;
  created_at: string;
};

export type RequirementsTask = RequirementsTaskSummary & {
  body_markdown: string;
  revision: number;
  created_at: string;
  updated_at: string;
  comments: TaskComment[];
  children: RequirementsTaskSummary[];
};
function requirementsTasksPath(projectId: number): string {
  return `/projects/${projectId}/requirements-tasks`;
}
export function listRequirementsTasks(projectId: number, signal?: AbortSignal) {
  return request<RequirementsTaskSummary[]>(requirementsTasksPath(projectId), {
    signal,
  });
}

export function getRequirementsTask(
  projectId: number,
  taskId: number,
  signal?: AbortSignal,
) {
  return request<RequirementsTask>(
    `${requirementsTasksPath(projectId)}/${taskId}`,
    { signal },
  );
}

export function updateRequirementsStatus(
  projectId: number,
  task: RequirementsTask,
  status: TaskStatus,
) {
  return request<RequirementsTask>(
    `${requirementsTasksPath(projectId)}/${task.id}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, expected_revision: task.revision }),
    },
  );
}
