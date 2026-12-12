import type { Agent } from "@/features/runs/api";

export function workspaceLink(
  projectId: number,
  view: Agent | "project" = "project",
  sessionId?: number,
  ticketId?: number,
) {
  const query =
    view === "requirements" && sessionId && ticketId
      ? `?ticket=${ticketId}`
      : "";
  return `#project/${projectId}/${view}${sessionId ? `/${sessionId}` : ""}${query}`;
}

export function readWorkspace() {
  const match =
    /^#project\/(\d+)\/(project|requirements|coding|technicalLead)(?:\/(\d+)(?:\?ticket=(\d+))?)?$/.exec(
      window.location.hash,
    );
  return {
    projectId: match?.[1] ?? "",
    view: (match?.[2] ?? "project") as Agent | "project",
    ticketId:
      match?.[2] === "requirements" && match[4] ? Number(match[4]) : undefined,
    sessionId: match?.[3] ? Number(match[3]) : undefined,
  };
}

export function rememberSession(
  projectId: number,
  agent: Agent,
  sessionId: number,
  ticketId?: number,
) {
  window.history.replaceState(
    null,
    "",
    workspaceLink(projectId, agent, sessionId, ticketId),
  );
}
