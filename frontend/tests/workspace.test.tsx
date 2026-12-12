import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import Home from "@/app/page";
import type { RequirementsChat } from "@/features/requirements/api";
import type {
  RequirementsTask,
  RequirementsTaskSummary,
} from "@/features/tickets/api";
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
  vi.unstubAllGlobals();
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

const frontendTicket: RequirementsTaskSummary = {
  id: 10,
  title: "Frontend implementation",
  ticket_type: "task",
  status: "todo",
  parent_task_id: 9,
  layer: "frontend",
};
const backendTicket: RequirementsTaskSummary = {
  ...frontendTicket,
  id: 11,
  title: "Backend implementation",
  layer: "backend",
};
const story: RequirementsTask = {
  id: 9,
  title: "Account story",
  ticket_type: "story",
  status: "backlog",
  parent_task_id: null,
  layer: null,
  body_markdown: "As a user, I can edit my account.",
  revision: 3,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  comments: [
    {
      id: 1,
      outcome: "ready",
      body_markdown: "Reviewed by the Technical Lead.",
      created_at: "2026-01-01T00:00:00Z",
    },
  ],
  children: [frontendTicket, backendTicket],
};

function mockRequirementsWorkspace({
  latestTicketId,
  turns = [],
}: {
  latestTicketId?: number;
  turns?: RequirementsChat["turns"];
} = {}) {
  const session = {
    id: 4,
    title: "Review session",
    created_at: story.created_at,
  };
  const chat: RequirementsChat = {
    session,
    turns,
    latest_run: latestTicketId
      ? {
          id: 21,
          agent: "requirements",
          session_id: 4,
          operation: "message",
          status: "completed",
          message: "Review this ticket",
          ticket_id: latestTicketId,
          turn_id: null,
          error: null,
        }
      : null,
  };
  const topLevel = { ...frontendTicket, parent_task_id: null, layer: null };
  const fetchMock = vi.fn(async (url: URL, options: RequestInit) => {
    switch (url.pathname) {
      case "/projects":
        return Response.json([{ id: 1, name: "repo", owner: "org" }]);
      case "/projects/1/requirements-sessions":
        return Response.json([session]);
      case "/projects/1/requirements-sessions/4":
        return Response.json(chat);
      case "/projects/1/requirements-tasks":
        return Response.json([
          story,
          frontendTicket,
          backendTicket,
          { ...topLevel, id: 12, title: "Standalone task" },
          { ...topLevel, id: 13, title: "Standalone bug", ticket_type: "bug" },
          {
            ...frontendTicket,
            id: 14,
            title: "Child story",
            ticket_type: "story",
          },
          { ...story, id: 15, title: "Completed story", status: "done" },
        ]);
      case "/projects/1/requirements-tasks/9":
        return Response.json(
          options.method === "PATCH"
            ? { ...story, status: "todo", revision: 4 }
            : story,
        );
      case "/projects/1/requirements-tasks/10":
      case "/projects/1/requirements-tasks/11":
        return Response.json({
          ...story,
          ...(url.pathname.endsWith("/10") ? frontendTicket : backendTicket),
          body_markdown: "Implementation details",
          children: [],
          comments: [],
        });
      default:
        throw new Error(`Unexpected request ${url.pathname}`);
    }
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

it("lists only user stories and opens and updates their details", async () => {
  window.history.replaceState(null, "", workspaceLink(1, "requirements", 4));
  const fetchMock = mockRequirementsWorkspace();
  render(<Home />);

  fireEvent.click(await screen.findByRole("tab", { name: "User stories" }));
  const panel = within(screen.getByRole("tabpanel", { name: "User stories" }));
  const storyButton = await panel.findByRole("button", {
    name: /^Account story\s*Backlog$/,
  });
  expect(
    panel.getByRole("button", { name: /^Completed story\s*Done$/ }),
  ).toBeTruthy();
  for (const title of [
    frontendTicket.title,
    backendTicket.title,
    "Standalone task",
    "Standalone bug",
    "Child story",
  ])
    expect(panel.queryByText(title)).toBeNull();

  fireEvent.click(storyButton);
  expect(await panel.findByText(story.body_markdown)).toBeTruthy();
  expect(panel.getByText("Reviewed by the Technical Lead.")).toBeTruthy();
  expect(panel.queryByText("Implementation tickets")).toBeNull();
  const status = panel.getByRole<HTMLSelectElement>("combobox", {
    name: "Status",
  });
  fireEvent.change(status, { target: { value: "todo" } });
  await panel.findByRole("button", { name: /^Account story\s*To do$/ });
  expect(status.value).toBe("todo");
  const update = fetchMock.mock.calls.find(
    ([, { method }]) => method === "PATCH",
  );
  expect(update?.[0].pathname).toBe("/projects/1/requirements-tasks/9");
  expect(update?.[1].body).toBe(
    JSON.stringify({ status: "todo", expected_revision: 3 }),
  );
});

it.each(["deep link", "saved session"])(
  "clears an implementation ticket restored from a %s",
  async (source) => {
    const fromLink = source === "deep link";
    const ticket = fromLink ? frontendTicket : backendTicket;
    window.history.replaceState(
      null,
      "",
      workspaceLink(1, "requirements", 4, fromLink ? ticket.id : undefined),
    );
    const fetchMock = mockRequirementsWorkspace({ latestTicketId: ticket.id });
    render(<Home />);

    const composer = await screen.findByRole<HTMLTextAreaElement>("textbox", {
      name: "Message Requirements Agent",
    });
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([url]) =>
          url.pathname.endsWith(`/requirements-tasks/${ticket.id}`),
        ),
      ).toBe(true);
      expect(window.location.hash).toBe("#project/1/requirements/4");
      expect(composer.disabled).toBe(false);
    });
    expect(screen.queryByText(ticket.title)).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Clear task selection" }),
    ).toBeNull();
  },
);

it("only links eligible saved stories from proposal history", async () => {
  window.history.replaceState(null, "", workspaceLink(1, "requirements", 4));
  const turns: RequirementsChat["turns"] = [story, frontendTicket].map(
    (ticket) => ({
      id: ticket.id,
      message: "Draft a ticket",
      reply_markdown: null,
      error: null,
      proposal: {
        task_id: null,
        operation: "create",
        title: `Draft for ${ticket.title}`,
        body_markdown: "Proposal content",
        status: ticket.status,
        ticket_type: ticket.ticket_type,
        state: "applied",
        applied_task_id: ticket.id,
      },
    }),
  );
  mockRequirementsWorkspace({ turns });
  render(<Home />);

  fireEvent.click(await screen.findByRole("tab", { name: "Proposals" }));
  const panel = within(screen.getByRole("tabpanel", { name: "Proposals" }));
  const storyProposal = await panel.findByRole("heading", {
    name: `Draft for ${story.title}`,
  });
  const implementationProposal = panel.getByRole("heading", {
    name: `Draft for ${frontendTicket.title}`,
  });
  expect(
    await within(storyProposal.parentElement as HTMLElement).findByRole(
      "button",
      {
        name: "View saved task",
      },
    ),
  ).toBeTruthy();
  expect(
    within(implementationProposal.parentElement as HTMLElement).queryByRole(
      "button",
      { name: "View saved task" },
    ),
  ).toBeNull();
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
