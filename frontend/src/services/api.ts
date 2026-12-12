export type Project = {
  id: number;
  owner: string;
  name: string;
  ssh_url: string;
  created_at: string;
};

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

function apiEndpoint(path: string): URL {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!base) {
    throw new Error("Set NEXT_PUBLIC_API_BASE_URL to the FastAPI base URL.");
  }

  const invalidBase =
    "NEXT_PUBLIC_API_BASE_URL must be a valid HTTP(S) base URL.";
  let url: URL;
  try {
    url = new URL(base);
  } catch {
    throw new Error(invalidBase);
  }

  if (
    (url.protocol !== "http:" && url.protocol !== "https:") ||
    url.username ||
    url.password ||
    url.search ||
    url.hash
  ) {
    throw new Error(invalidBase);
  }

  url.pathname = `${url.pathname.replace(/\/+$/, "")}${path}`;
  return url;
}

export async function createProject(sshUrl: string): Promise<Project> {
  const endpoint = apiEndpoint("/projects");
  const timeout = AbortSignal.timeout(135_000);
  const timeoutMessage = "The onboarding request timed out. Try again.";
  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ssh_url: sshUrl.trim() }),
    signal: timeout,
  }).catch(() => {
    throw new Error(
      timeout.aborted
        ? timeoutMessage
        : "Could not reach the onboarding service. Try again.",
    );
  });

  const result: (Project & { detail?: unknown }) | null = await response
    .json()
    .catch(() => null);
  if (timeout.aborted) {
    throw new Error(timeoutMessage);
  }

  if (!response.ok) {
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : response.status === 422
          ? "Enter a GitHub SSH URL to continue."
          : "The onboarding service could not complete the request. Try again.",
    );
  }

  if (typeof result?.owner !== "string" || typeof result.name !== "string") {
    throw new Error("The onboarding service returned an unexpected response.");
  }

  return result;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const endpoint = apiEndpoint(path);
  const response = await fetch(endpoint, {
    cache: "no-store",
    ...options,
  }).catch((error: unknown) => {
    if (options.signal?.aborted) throw error;
    throw new Error(
      "Could not reach FastAPI. Check that the backend is running.",
    );
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : response.status === 422
          ? "Enter a message between 1 and 12,000 characters."
          : "The backend could not complete this request. Try again.",
    );
  }
  return result;
}

function sessionsPath(projectId: number): string {
  return `/projects/${projectId}/coding-sessions`;
}

export function listProjects(signal: AbortSignal): Promise<Project[]> {
  return request("/projects", { signal });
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

export function projectActivity(projectId: number, signal: AbortSignal) {
  return request<ActiveChat[]>(`/projects/${projectId}/activity`, { signal });
}

export function runEvents(projectId: number, runId: number, after: number) {
  const url = apiEndpoint(`/projects/${projectId}/runs/${runId}/events`);
  if (after) url.searchParams.set("after", String(after));
  return new EventSource(url);
}

async function submitRun(path: string, payload: Record<string, unknown> = {}) {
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
  sessionStorage.removeItem(key);
  return run;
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

export type RequirementsSession = {
  id: number;
  title: string;
  created_at: string;
};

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

function requirementsTasksPath(projectId: number): string {
  return `/projects/${projectId}/requirements-tasks`;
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

export type TechnicalLeadSession = {
  id: number;
  story_id: number | null;
  created_at: string;
};

export type AppliedReview = {
  comment: TaskComment;
  tickets: RequirementsTaskSummary[];
  existing_tickets: RequirementsTaskSummary[];
};

export type TechnicalReview = {
  outcome: ReviewOutcome;
  comment_markdown: string;
  tickets: { layer: TaskLayer; title: string; body_markdown: string }[];
  state: "pending" | "superseded" | "applied";
  applied: AppliedReview | null;
};

export type TechnicalLeadChat = {
  latest_run: AgentRun | null;
  session: TechnicalLeadSession;
  story: RequirementsTask | null;
  turns: {
    id: number;
    message: string;
    reply_markdown: string | null;
    error: string | null;
    review: TechnicalReview | null;
  }[];
};

function technicalLeadPath(projectId: number) {
  return `/projects/${projectId}/technical-lead-sessions`;
}

export function listTechnicalLeadSessions(
  projectId: number,
  signal: AbortSignal,
) {
  return request<TechnicalLeadSession[]>(technicalLeadPath(projectId), {
    signal,
  });
}

export function createTechnicalLeadSession(projectId: number) {
  return request<TechnicalLeadSession>(technicalLeadPath(projectId), {
    method: "POST",
  });
}

export function getTechnicalLeadChat(
  projectId: number,
  sessionId: number,
  signal?: AbortSignal,
) {
  return request<TechnicalLeadChat>(
    `${technicalLeadPath(projectId)}/${sessionId}`,
    { signal },
  );
}

export function selectTechnicalLeadStory(
  projectId: number,
  sessionId: number,
  storyId: number,
) {
  return request<TechnicalLeadChat>(
    `${technicalLeadPath(projectId)}/${sessionId}/story`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ story_id: storyId }),
    },
  );
}

export function sendTechnicalLeadMessage(
  projectId: number,
  sessionId: number,
  message: string,
) {
  return submitRun(`${technicalLeadPath(projectId)}/${sessionId}/messages`, {
    message,
  });
}

export function runTechnicalReview(projectId: number, sessionId: number) {
  return submitRun(`${technicalLeadPath(projectId)}/${sessionId}/reviews`, {});
}

export function applyTechnicalReview(
  projectId: number,
  sessionId: number,
  turnId: number,
) {
  return request<AppliedReview>(
    `${technicalLeadPath(projectId)}/${sessionId}/reviews/${turnId}/apply`,
    { method: "POST" },
  );
}
