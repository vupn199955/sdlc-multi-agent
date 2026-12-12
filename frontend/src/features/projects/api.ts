import type { ActiveChat } from "@/features/runs/api";
import { apiEndpoint, request } from "@/lib/http";
export type Project = {
  id: number;
  owner: string;
  name: string;
  ssh_url: string;
  created_at: string;
};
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
export function listProjects(signal: AbortSignal): Promise<Project[]> {
  return request("/projects", { signal });
}
export function projectActivity(projectId: number, signal: AbortSignal) {
  return request<ActiveChat[]>(`/projects/${projectId}/activity`, { signal });
}
