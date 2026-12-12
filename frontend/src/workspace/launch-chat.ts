import { createCodingSession } from "@/features/coding/api";
import { createRequirementsSession } from "@/features/requirements/api";
import type { Agent } from "@/features/runs/api";
import {
  confirmTechnicalReviewSubmission,
  createTechnicalLeadSession,
  getTechnicalLeadChat,
  runTechnicalReview,
  selectTechnicalLeadStory,
} from "@/features/technical-lead/api";
import { workspaceLink } from "./workspace-navigation";

type PendingReview = {
  sessionId: number;
  step: "story" | "review" | "confirm";
};

async function launchReview(projectId: number, ticketId: number) {
  const key = `ticket-review:${projectId}:${ticketId}`;
  const stored = sessionStorage.getItem(key);
  const pending: PendingReview = stored
    ? JSON.parse(stored)
    : {
        sessionId: (await createTechnicalLeadSession(projectId)).id,
        step: "story",
      };
  const { sessionId } = pending;
  function save(step: PendingReview["step"]) {
    pending.step = step;
    sessionStorage.setItem(key, JSON.stringify(pending));
  }
  if (pending.step === "story") {
    save("story");
    await selectTechnicalLeadStory(projectId, sessionId, ticketId);
    save("review");
  }
  async function reviewExists() {
    const chat = await getTechnicalLeadChat(projectId, sessionId);
    if (chat.latest_run?.operation !== "review") return false;
    confirmTechnicalReviewSubmission(projectId, sessionId);
    return true;
  }
  if (pending.step !== "confirm" || !(await reviewExists())) {
    save("confirm");
    try {
      await runTechnicalReview(projectId, sessionId);
    } catch (error) {
      if (!(await reviewExists())) throw error;
    }
  }
  sessionStorage.removeItem(key);
  return sessionId;
}

export async function launchChat(
  projectId: number,
  ticketId: number,
  agent: Agent,
) {
  const origin = window.location.hash;
  let sessionId: number;
  switch (agent) {
    case "technicalLead":
      sessionId = await launchReview(projectId, ticketId);
      break;
    case "coding":
      sessionId = (await createCodingSession(projectId, ticketId)).id;
      break;
    case "requirements":
      sessionId = (await createRequirementsSession(projectId)).id;
      break;
  }
  if (window.location.hash === origin) {
    window.location.hash = workspaceLink(projectId, agent, sessionId, ticketId);
  }
}
