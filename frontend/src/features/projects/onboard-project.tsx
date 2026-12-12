import { type SubmitEvent, useRef, useState } from "react";
import { createProject, type Project } from "@/features/projects/api";

export function OnboardProject({
  onProject,
}: {
  onProject: (project: Project) => void;
}) {
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [sshUrl, setSshUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function onboard(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || !sshUrl.trim()) return;
    setSubmitting(true);
    setError("");
    try {
      const project = await createProject(sshUrl);
      onProject(project);
      dialog.current?.close();
      setSuccess(`${project.owner}/${project.name} was cloned and added.`);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not onboard the project.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <button
        ref={trigger}
        type="button"
        aria-haspopup="dialog"
        className="agent-secondary flex w-full items-center justify-center gap-2 py-2.5 text-sm"
        onClick={() => {
          setSshUrl("");
          setSuccess("");
          setError("");
          dialog.current?.showModal();
          input.current?.focus();
        }}
      >
        <span aria-hidden="true" className="text-lg leading-none">
          +
        </span>
        Onboard project
      </button>
      <p
        role="status"
        className="text-xs wrap-anywhere text-emerald-800 empty:sr-only dark:text-emerald-300"
      >
        {success}
      </p>
      <dialog
        ref={dialog}
        aria-labelledby="onboard-title"
        onCancel={(event) => {
          if (submitting) event.preventDefault();
        }}
        onClose={() => trigger.current?.focus()}
        className="m-auto w-[min(28rem,calc(100%-2rem))] rounded-2xl border border-stone-200 bg-white p-6 text-stone-950 shadow-xl backdrop:bg-black/45 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-50"
      >
        <h2
          id="onboard-title"
          className="mb-5 text-xl font-semibold tracking-tight"
        >
          Onboard project
        </h2>
        <form onSubmit={onboard} aria-busy={submitting}>
          <label htmlFor="ssh-url" className="mb-2 block text-sm font-medium">
            GitHub SSH URL
          </label>
          <input
            ref={input}
            id="ssh-url"
            type="text"
            value={sshUrl}
            onChange={(event) => {
              setSshUrl(event.target.value);
              setError("");
            }}
            placeholder="git@github.com:owner/repo.git"
            autoCapitalize="none"
            autoComplete="off"
            spellCheck={false}
            required
            readOnly={submitting}
            className="agent-field font-mono"
          />
          {error && (
            <p role="alert" className="agent-error mt-2">
              {error}
            </p>
          )}
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <button
              type="button"
              disabled={submitting}
              className="agent-secondary"
              onClick={() => dialog.current?.close()}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !sshUrl.trim()}
              className="agent-primary"
            >
              {submitting ? "Cloning…" : "Clone repository"}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
