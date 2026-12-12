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

export function createCodingSession(projectId: number): Promise<CodingSession> {
  return request(sessionsPath(projectId), { method: "POST" });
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
): Promise<CodingChat> {
  return request(`${sessionsPath(projectId)}/${sessionId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
}

export function retryCodingPublish(
  projectId: number,
  sessionId: number,
): Promise<CodingSession> {
  return request(`${sessionsPath(projectId)}/${sessionId}/retry-publishing`, {
    method: "POST",
  });
}
