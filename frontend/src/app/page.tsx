"use client";

import { type SubmitEvent, useState } from "react";

type Feedback = {
  kind: "success" | "error";
  message: string;
};

export default function Home() {
  const [sshUrl, setSshUrl] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>();

  async function onboardProject(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setFeedback(undefined);

    try {
      const response = await fetch("/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ssh_url: sshUrl.trim() }),
      });
      const result = await response.json();

      if (!response.ok) {
        setFeedback({
          kind: "error",
          message:
            typeof result.detail === "string"
              ? result.detail
              : "Enter a GitHub SSH URL to continue.",
        });
        return;
      }

      setSshUrl("");
      setFeedback({
        kind: "success",
        message: `${result.owner}/${result.name} was cloned and saved.`,
      });
    } catch {
      setFeedback({
        kind: "error",
        message: "Could not reach the onboarding service. Try again.",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="min-h-dvh bg-stone-100 px-5 py-16 font-sans text-stone-950 sm:py-28 dark:bg-stone-950 dark:text-stone-50">
      <div className="mx-auto max-w-xl">
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
          Onboard a project
        </h1>
        <p className="mt-4 text-base text-stone-600 dark:text-stone-300">
          Clone a GitHub repository to this machine and register it as a
          project.
        </p>

        <form
          onSubmit={onboardProject}
          aria-busy={isSubmitting}
          className="mt-8 rounded-2xl border border-stone-200 bg-white p-6 shadow-sm sm:p-8 dark:border-stone-700 dark:bg-stone-900"
        >
          <label htmlFor="ssh-url" className="block text-sm font-medium">
            GitHub SSH URL
          </label>
          <input
            id="ssh-url"
            name="ssh_url"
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
            readOnly={isSubmitting}
            className="mt-2 w-full rounded-lg border border-stone-300 bg-stone-50 px-3 py-3 font-mono text-sm placeholder:text-stone-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700 dark:border-stone-600 dark:bg-stone-950 dark:placeholder:text-stone-400 dark:focus-visible:outline-emerald-400"
          />
          <button
            type="submit"
            disabled={isSubmitting}
            className="mt-5 rounded-lg bg-emerald-800 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700 disabled:cursor-wait disabled:opacity-60 dark:bg-emerald-400 dark:text-emerald-950 dark:hover:bg-emerald-300"
          >
            {isSubmitting ? "Cloning repository…" : "Onboard project"}
          </button>
        </form>

        <div role="status" className="mt-4">
          {feedback && (
            <p
              className={
                feedback.kind === "error"
                  ? "break-words rounded-lg bg-red-50 px-4 py-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200"
                  : "break-words rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200"
              }
            >
              {feedback.message}
            </p>
          )}
        </div>
      </div>
    </main>
  );
}
