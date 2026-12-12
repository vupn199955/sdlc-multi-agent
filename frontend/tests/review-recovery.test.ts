import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { launchChat } from "@/workspace/launch-chat";

const base = "/projects/1/technical-lead-sessions";
const session = `${base}/5`;
beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://api.test");
  window.history.replaceState(null, "", "/#project/1/project");
});
afterEach(() => {
  sessionStorage.clear();
  vi.unstubAllEnvs();
});

function backend(steps: [string, unknown][]) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", async (url: URL) => {
    calls.push(url.pathname);
    const step = steps[calls.length - 1];
    if (!step || step[0] !== url.pathname) throw Error("Unexpected request");
    if (step[1] instanceof Error) throw step[1];
    return Response.json(step[1]);
  });
  return () => expect(calls).toEqual(steps.map(([path]) => path));
}

it("resumes at story selection after a partial failure", async () => {
  const verify = backend([
    [base, { id: 5 }],
    [`${session}/story`, Error()],
    [`${session}/story`, {}],
    [`${session}/reviews`, {}],
  ]);
  await expect(launchChat(1, 9, "technicalLead")).rejects.toThrow();
  await launchChat(1, 9, "technicalLead");
  verify();
});

it("opens a review accepted before the response was lost", async () => {
  const verify = backend([
    [base, { id: 5 }],
    [`${session}/story`, {}],
    [`${session}/reviews`, Error()],
    [session, { latest_run: { operation: "review" } }],
  ]);
  await launchChat(1, 9, "technicalLead");
  expect(sessionStorage.length).toBe(0);
  expect(window.location.hash).toBe("#project/1/technicalLead/5");
  verify();
});

it("rechecks an uncertain review before resubmitting to the same session", async () => {
  const verify = backend([
    [base, { id: 5 }],
    [`${session}/story`, {}],
    [`${session}/reviews`, Error()],
    [session, Error()],
    [session, { latest_run: null }],
    [`${session}/reviews`, {}],
  ]);
  await expect(launchChat(1, 9, "technicalLead")).rejects.toThrow();
  await launchChat(1, 9, "technicalLead");
  verify();
});
