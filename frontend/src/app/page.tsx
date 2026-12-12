"use client";

import { useEffect, useState } from "react";
import { listProjects, type Project } from "@/services/api";
import { OnboardProject } from "./onboard-project";
import { ProjectWorkspace } from "./project-workspace";
import { RequirementsWorkspace } from "./requirements-workspace";
import { TechnicalLeadWorkspace } from "./technical-lead-workspace";
import { TicketBoard } from "./ticket-board";
import { WorkspacePane } from "./workspace-pane";

const agents = [
  {
    view: "requirements",
    name: "Requirements Agent",
    description: "Draft, review, and track project tasks.",
  },
  {
    view: "technicalLead",
    name: "Technical Lead Agent",
    description:
      "Review stories for blockers and draft implementation tickets.",
  },
  {
    view: "coding",
    name: "Coding Agent",
    description: "Implement changes and review pull request status.",
  },
] as const;

type WorkspaceView = "project" | (typeof agents)[number]["view"];

export default function Home() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [view, setView] = useState<WorkspaceView>("project");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [running, setRunning] = useState(false);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 48rem)");
    const update = () => setExpanded(desktop.matches);
    update();
    desktop.addEventListener("change", update);
    return () => desktop.removeEventListener("change", update);
  }, []);

  const noProjects = !loading && !loadError && projects.length === 0;
  const selectedProject = projects.find(
    (project) => String(project.id) === projectId,
  );

  useEffect(() => {
    if (!loading) return;
    const controller = new AbortController();
    listProjects(controller.signal)
      .then((saved) => {
        if (!controller.signal.aborted) {
          setProjects((current) => {
            const ids = new Set(saved.map(({ id }) => id));
            return [...saved, ...current.filter(({ id }) => !ids.has(id))];
          });
        }
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setLoadError(error.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [loading]);

  return (
    <div className="flex min-h-dvh flex-col bg-stone-50 font-sans text-stone-950 md:grid md:grid-cols-[16rem_minmax(0,1fr)] md:grid-rows-[auto_1fr] dark:bg-stone-900 dark:text-stone-50">
      <aside
        aria-label="Project navigation"
        className="min-w-0 space-y-3 border-b border-stone-200 p-4 md:border-b-0 dark:border-stone-800"
      >
        <div className="mb-5 flex items-center gap-2.5 text-sm font-semibold tracking-tight">
          <span
            aria-hidden="true"
            className="grid size-7 place-items-center rounded-lg bg-emerald-800 text-white dark:bg-emerald-400 dark:text-emerald-950"
          >
            <svg
              aria-hidden="true"
              width="16"
              height="16"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinejoin="round"
            >
              <path d="m8 2 6 3.5L8 9 2 5.5 8 2Zm-6 6.5L8 12l6-3.5M2 11.5 8 15l6-3.5" />
            </svg>
          </span>
          SDLC Workspace
        </div>
        <h2>
          <button
            type="button"
            aria-expanded={expanded}
            aria-controls="repository-list"
            onClick={() => setExpanded(!expanded)}
            className="flex w-full items-center justify-between rounded-md py-1 text-left text-sm font-semibold focus-visible:outline-2 focus-visible:outline-emerald-600"
          >
            Projects
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              className={expanded ? "size-4" : "size-4 -rotate-90"}
            >
              <path d="m4 6 4 4 4-4" />
            </svg>
          </button>
        </h2>
        <OnboardProject
          onProject={(project) =>
            setProjects((current) =>
              current.some(({ id }) => id === project.id)
                ? current
                : [...current, project],
            )
          }
        />
        <div id="repository-list" hidden={!expanded}>
          {loading && (
            <p
              role="status"
              className="px-2 text-sm text-stone-600 dark:text-stone-400"
            >
              Loading projects…
            </p>
          )}
          {noProjects && (
            <p className="px-2 text-sm text-stone-600 dark:text-stone-400">
              No projects yet.
            </p>
          )}
          <ul
            aria-label="Repositories"
            className={`grid max-h-[32dvh] gap-1 overflow-y-auto p-1 ${view === "project" ? "md:max-h-[calc(100dvh-12rem)]" : ""}`}
          >
            {projects.map((project) => (
              <li key={project.id} className="min-w-0">
                <button
                  type="button"
                  title={`${project.owner}/${project.name}`}
                  className="agent-list-item truncate"
                  aria-pressed={selectedProject?.id === project.id}
                  disabled={loading || running}
                  onClick={() => {
                    setProjectId(String(project.id));
                    setView("project");
                  }}
                >
                  {project.owner}/{project.name}
                </button>
              </li>
            ))}
          </ul>
        </div>
        {loadError && (
          <div className="mb-3 space-y-2">
            <p className="agent-error" role="alert">
              {loadError}
            </p>
            <button
              type="button"
              className="agent-secondary"
              onClick={() => {
                setLoading(true);
                setLoadError("");
              }}
            >
              Retry
            </button>
          </div>
        )}
        {view !== "project" && (
          <button
            type="button"
            className="agent-secondary mb-3 w-full text-left"
            disabled={running}
            onClick={() => setView("project")}
          >
            Back to project
          </button>
        )}
      </aside>
      {selectedProject && view === "requirements" ? (
        <RequirementsWorkspace
          key={selectedProject.id}
          project={selectedProject}
          running={running}
          onRunningChange={setRunning}
        />
      ) : selectedProject && view === "technicalLead" ? (
        <TechnicalLeadWorkspace
          key={selectedProject.id}
          project={selectedProject}
          running={running}
          onRunningChange={setRunning}
        />
      ) : selectedProject && view === "coding" ? (
        <ProjectWorkspace
          key={selectedProject.id}
          project={selectedProject}
          running={running}
          onRunningChange={setRunning}
        />
      ) : selectedProject ? (
        <WorkspacePane title="Project workspace" label="Project overview">
          <h2 className="font-mono text-base font-semibold wrap-anywhere text-emerald-800 dark:text-emerald-300">
            {selectedProject.owner}/{selectedProject.name}
          </h2>
          <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {agents.map((agent) => (
              <button
                key={agent.view}
                type="button"
                className="agent-entry justify-start"
                onClick={() => setView(agent.view)}
              >
                <span className="flex w-full items-start justify-between gap-2 text-base font-semibold">
                  {agent.name}
                  <span
                    aria-hidden="true"
                    className="text-emerald-700 dark:text-emerald-400"
                  >
                    →
                  </span>
                </span>
                <span className="text-sm text-stone-600 dark:text-stone-400">
                  {agent.description}
                </span>
              </button>
            ))}
          </div>
          <TicketBoard
            key={selectedProject.id}
            projectId={selectedProject.id}
          />
        </WorkspacePane>
      ) : (
        <WorkspacePane
          title="Project workspace"
          className="agent-empty min-h-80 rounded-xl border border-dashed border-stone-300 dark:border-stone-700"
          label="Project selection"
        >
          <h2>
            {noProjects
              ? "Onboard your first project"
              : "Select a project to start"}
          </h2>
          <p>
            {noProjects
              ? "Use Onboard project to add a GitHub repository."
              : "Choose a repository from Projects to open its agent workspaces."}
          </p>
        </WorkspacePane>
      )}
    </div>
  );
}
