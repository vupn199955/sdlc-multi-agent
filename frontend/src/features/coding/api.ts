import { type AgentRun, submitRun } from "@/features/runs/api";
import { request } from "@/lib/http";
export type CodingSession = {
  id: number;
  title: string;
  created_at: string;
  ticket_id: number | null;
  task_branch: string | null;
  delivery_status: string;
  delivery_message: string | null;
  pr_url: string | null;
  read_only: boolean;
  can_retry_publishing: boolean;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant" | "status";
  text: string;
};

export type CodingChat = {
  latest_run: AgentRun | null;
  session: CodingSession;
  messages: ChatMessage[];
};
function sessionsPath(projectId: number): string {
  return `/projects/${projectId}/coding-sessions`;
}
export function listCodingSessions(
  projectId: number,
  signal: AbortSignal,
): Promise<CodingSession[]> {
  return request(sessionsPath(projectId), { signal });
}

export function createCodingSession(
  projectId: number,
  ticketId?: number,
): Promise<CodingSession> {
  return request(sessionsPath(projectId), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticket_id: ticketId }),
  });
}

export function getCodingSession(
  projectId: number,
  sessionId: number,
  signal: AbortSignal,
): Promise<CodingChat> {
  return request(`${sessionsPath(projectId)}/${sessionId}`, { signal });
}
export function sendCodingMessage(
  projectId: number,
  sessionId: number,
  message: string,
) {
  return submitRun(`${sessionsPath(projectId)}/${sessionId}/messages`, {
    message,
  });
}

export function retryCodingPublish(projectId: number, sessionId: number) {
  return submitRun(`${sessionsPath(projectId)}/${sessionId}/retry-publishing`);
}
