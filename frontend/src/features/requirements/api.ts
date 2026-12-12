import { type AgentRun, submitRun } from "@/features/runs/api";
import type {
  RequirementsTask,
  TaskStatus,
  TicketType,
} from "@/features/tickets/api";
import { request } from "@/lib/http";
export type RequirementsSession = {
  id: number;
  title: string;
  created_at: string;
};
export type RequirementsProposal = {
  operation: "create" | "update";
  task_id: number | null;
  title: string;
  body_markdown: string;
  status: TaskStatus;
  ticket_type: TicketType | null;
  state: "pending" | "superseded" | "applied";
  applied_task_id: number | null;
};

export type RequirementsChat = {
  latest_run: AgentRun | null;
  session: RequirementsSession;
  turns: {
    id: number;
    message: string;
    reply_markdown: string | null;
    error: string | null;
    proposal: RequirementsProposal | null;
  }[];
};

function requirementsSessionsPath(projectId: number): string {
  return `/projects/${projectId}/requirements-sessions`;
}
export function listRequirementsSessions(
  projectId: number,
  signal: AbortSignal,
) {
  return request<RequirementsSession[]>(requirementsSessionsPath(projectId), {
    signal,
  });
}

export function createRequirementsSession(projectId: number) {
  return request<RequirementsSession>(requirementsSessionsPath(projectId), {
    method: "POST",
  });
}

export function getRequirementsChat(
  projectId: number,
  sessionId: number,
  signal?: AbortSignal,
) {
  return request<RequirementsChat>(
    `${requirementsSessionsPath(projectId)}/${sessionId}`,
    { signal },
  );
}

export function sendRequirementsMessage(
  projectId: number,
  sessionId: number,
  message: string,
  taskId?: number,
) {
  return submitRun(
    `${requirementsSessionsPath(projectId)}/${sessionId}/messages`,
    { message, selected_task_id: taskId },
  );
}

export function applyRequirementsProposal(
  projectId: number,
  sessionId: number,
  turnId: number,
) {
  return request<RequirementsTask>(
    `${requirementsSessionsPath(projectId)}/${sessionId}/proposals/${turnId}/apply`,
    {
      method: "POST",
    },
  );
}
