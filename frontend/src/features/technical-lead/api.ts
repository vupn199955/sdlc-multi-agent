import {
  type AgentRun,
  clearPendingSubmission,
  submitRun,
} from "@/features/runs/api";
import type {
  RequirementsTask,
  RequirementsTaskSummary,
  ReviewOutcome,
  TaskComment,
  TaskLayer,
} from "@/features/tickets/api";
import { request } from "@/lib/http";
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

export function confirmTechnicalReviewSubmission(
  projectId: number,
  sessionId: number,
) {
  clearPendingSubmission(
    `${technicalLeadPath(projectId)}/${sessionId}/reviews`,
  );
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
