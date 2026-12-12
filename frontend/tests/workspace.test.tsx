import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import Home from "@/app/page";
import { readWorkspace, workspaceLink } from "@/workspace/workspace-navigation";

beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://api.test");
  window.history.replaceState(null, "", "/#project/1/project");
  vi.stubGlobal("matchMedia", () => ({
    matches: true,
    addEventListener() {},
    removeEventListener() {},
  }));
});
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllEnvs();
});

it("round trips a requirements session and selected ticket", () => {
  const link = workspaceLink(1, "requirements", 4, 9);
  expect(link).toBe("#project/1/requirements/4?ticket=9");
  window.location.hash = link;
  expect(readWorkspace()).toEqual({
    projectId: "1",
    view: "requirements",
    sessionId: 4,
    ticketId: 9,
  });
});

it("launches the technical lead from a backlog story", async () => {
  const writes: string[] = [];
  vi.stubGlobal("fetch", async (url: URL, options: RequestInit) => {
    let data: unknown = [];
    if (options.method) writes.push(url.pathname);
    if (url.pathname === "/projects")
      data = [{ id: 1, name: "repo", owner: "org" }];
    if (url.pathname.endsWith("/requirements-tasks"))
      data = [
        { id: 9, title: "Story", ticket_type: "story", status: "backlog" },
      ];
    if (options.method === "POST" && url.pathname.endsWith("-sessions"))
      data = { id: 4 };
    if (url.pathname.endsWith("/reviews")) data = { id: 2, status: "queued" };
    if (url.pathname.endsWith("/4"))
      data = { session: { id: 4 }, turns: [], story: null };
    return Response.json(data);
  });
  render(<Home />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Start technical review" }),
  );
  await waitFor(() =>
    expect(window.location.hash).toBe("#project/1/technicalLead/4"),
  );
  expect(writes).toEqual([
    "/projects/1/technical-lead-sessions",
    "/projects/1/technical-lead-sessions/4/story",
    "/projects/1/technical-lead-sessions/4/reviews",
  ]);
});
