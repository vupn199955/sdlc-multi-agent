import { apiEndpoint, request } from "@/lib/http";
export type Agent = "coding" | "requirements" | "technicalLead";
export type RunStatus =
  | "queued"
  | "running"
  | "publishing"
  | "completed"
  | "failed"
  | "interrupted";
export type AgentRun = {
  id: number;
  agent: Agent;
  session_id: number;
  operation: "message" | "review" | "publish";
  message: string;
  ticket_id: number | null;
  turn_id: number | null;
  status: RunStatus;
  error: string | null;
};

export function activeStatus(status?: RunStatus) {
  return status === "queued" || status === "running" || status === "publishing";
}

export type ActiveChat = Pick<
  AgentRun,
  "id" | "agent" | "session_id" | "ticket_id" | "status"
>;
export function runEvents(projectId: number, runId: number, after: number) {
  const url = apiEndpoint(`/projects/${projectId}/runs/${runId}/events`);
  if (after) url.searchParams.set("after", String(after));
  return new EventSource(url);
}

export function clearPendingSubmission(path: string) {
  sessionStorage.removeItem(`agent-submission:${path}`);
}

export async function submitRun(
  path: string,
  payload: Record<string, unknown> = {},
) {
  const key = `agent-submission:${path}`;
  const body = JSON.stringify(payload);
  const pending = JSON.parse(sessionStorage.getItem(key) ?? "null");
  const id: string = pending?.body === body ? pending.id : crypto.randomUUID();
  sessionStorage.setItem(key, JSON.stringify({ body, id }));
  const run = await request<AgentRun>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, request_id: id }),
  });
  clearPendingSubmission(path);
  return run;
}
