"use client";

import { type SubmitEvent, useEffect, useState } from "react";
import { createProject, listProjects, type Project } from "@/services/api";
import { ProjectWorkspace } from "./project-workspace";
import { RequirementsWorkspace } from "./requirements-workspace";
import { TechnicalLeadWorkspace } from "./technical-lead-workspace";
import { TicketBoard } from "./ticket-board";

const workspaceNames = {
  project: "Project workspace",
  requirements: "Requirements Agent",
  technicalLead: "Technical Lead Agent",
  coding: "Coding Agent",
};

type WorkspaceView = keyof typeof workspaceNames;

function OnboardProject({
  onProject,
}: {
  onProject: (project: Project) => void;
}) {
  const [sshUrl, setSshUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    message: string;
  }>();

  async function onboard(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setFeedback(undefined);
    try {
      const project = await createProject(sshUrl);
      onProject(project);
      setSshUrl("");
      setFeedback({
        kind: "success",
        message: `${project.owner}/${project.name} was cloned and saved.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        message:
          error instanceof Error
            ? error.message
            : "Could not onboard the project.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <details className="rounded-xl border border-stone-200 px-3 py-2 dark:border-stone-700">
      <summary className="cursor-pointer text-sm font-medium">
        Onboard a project
      </summary>
      <form
        onSubmit={onboard}
        aria-busy={submitting}
        className="mt-3 grid gap-2"
      >
        <label htmlFor="ssh-url" className="text-xs font-medium">
          GitHub SSH URL
        </label>
        <input
          id="ssh-url"
          type="text"
          value={sshUrl}
          onChange={(event) => {
            setSshUrl(event.target.value);
            setFeedback(undefined);
          }}
          placeholder="git@github.com:owner/repo.git"
          autoCapitalize="none"
          autoComplete="off"
          spellCheck={false}
          required
          readOnly={submitting}
          className="agent-field font-mono"
        />
        <button type="submit" disabled={submitting} className="agent-secondary">
          {submitting ? "Cloning…" : "Clone repository"}
        </button>
        <div role="status" className="text-xs wrap-anywhere">
          {feedback && (
            <p
              className={
                feedback.kind === "error"
                  ? "agent-error"
                  : "text-emerald-800 dark:text-emerald-300"
              }
            >
              {feedback.message}
            </p>
          )}
        </div>
      </form>
    </details>
  );
}

export default function Home() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [view, setView] = useState<WorkspaceView>("project");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [running, setRunning] = useState(false);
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
    <main className="min-h-dvh bg-stone-100 px-4 py-8 font-sans text-stone-950 sm:px-8 sm:py-12 dark:bg-stone-950 dark:text-stone-50">
      <div className="mx-auto max-w-7xl">
        <header className="mb-7">
          <p className="text-sm font-semibold text-emerald-800 dark:text-emerald-400">
            SDLC Workspace
          </p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight sm:text-4xl">
            {workspaceNames[view]}
          </h1>
        </header>

        <div className="agent-panel grid overflow-hidden md:grid-cols-[17rem_minmax(0,1fr)] md:grid-rows-[auto_1fr]">
          <aside className="border-b border-stone-200 bg-stone-50 p-4 md:col-start-1 md:row-start-1 md:border-r md:border-b-0 dark:border-stone-800 dark:bg-stone-900/60">
            <label
              htmlFor="project"
              className="mb-2 block text-sm font-semibold"
            >
              Project
            </label>
            <select
              id="project"
              className="agent-field mb-3"
              value={projectId}
              disabled={loading || running || projects.length === 0}
              onChange={(event) => {
                setProjectId(event.target.value);
                setView("project");
              }}
            >
              <option value="" disabled>
                {loading
                  ? "Loading projects…"
                  : projects.length
                    ? "Select a project"
                    : "No projects available"}
              </option>
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.owner}/{project.name}
                </option>
              ))}
            </select>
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
            <OnboardProject
              onProject={(project) =>
                setProjects((current) =>
                  current.some(({ id }) => id === project.id)
                    ? current
                    : [...current, project],
                )
              }
            />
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
              projectId={selectedProject.id}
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
            <section
              className="min-h-100 min-w-0 p-6 sm:p-8"
              aria-labelledby="project-heading"
            >
              <h2
                id="project-heading"
                className="font-mono text-lg font-semibold wrap-anywhere"
              >
                {selectedProject.owner}/{selectedProject.name}
              </h2>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <button
                  type="button"
                  className="agent-entry"
                  onClick={() => setView("requirements")}
                >
                  <span className="text-base font-semibold">
                    Requirements Agent
                  </span>
                  <span className="text-sm text-stone-600 dark:text-stone-400">
                    Draft, review, and track project tasks.
                  </span>
                </button>
                <button
                  type="button"
                  className="agent-entry"
                  onClick={() => setView("technicalLead")}
                >
                  <span className="text-base font-semibold">
                    Technical Lead Agent
                  </span>
                  <span className="text-sm text-stone-600 dark:text-stone-400">
                    Review stories for blockers and draft implementation
                    tickets.
                  </span>
                </button>
                <button
                  type="button"
                  className="agent-entry"
                  onClick={() => setView("coding")}
                >
                  <span className="text-base font-semibold">Coding Agent</span>
                  <span className="text-sm text-stone-600 dark:text-stone-400">
                    Implement changes and review pull request status.
                  </span>
                </button>
              </div>
              <TicketBoard
                key={selectedProject.id}
                projectId={selectedProject.id}
              />
            </section>
          ) : (
            <section
              className="agent-empty min-h-100 md:col-start-2 md:row-span-2 md:row-start-1"
              aria-label="Project workspace"
            >
              <h2>Select a project to start</h2>
              <p>
                Choose an onboarded repository to open its agent workspaces.
              </p>
            </section>
          )}
        </div>
      </div>
    </main>
  );
}
