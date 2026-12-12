import { useEffect, useEffectEvent, useRef, useState } from "react";
import {
  type AgentRun,
  activeStatus,
  type RunStatus,
  runEvents,
} from "@/features/runs/api";
import { TaskMarkdown } from "@/shared/ui/task-markdown";

type Preview = {
  id: number;
  text: string;
  activity: string;
  status: RunStatus;
  reconnecting: boolean;
};

export function useChatRun(
  projectId: number,
  sessionId: number | undefined,
  saved: AgentRun | null | undefined,
  reload: () => void,
) {
  const [accepted, setAccepted] = useState<AgentRun>();
  const [preview, setPreview] = useState<Preview>();
  const reloadChat = useEffectEvent(reload);
  const local = accepted?.session_id === sessionId ? accepted : undefined;
  const run = saved && (!local || saved.id >= local.id) ? saved : local;
  const id = run?.id;
  const active = activeStatus(run?.status);

  useEffect(() => {
    if (!id || !active) return;
    let source: EventSource;
    let retry: number | undefined;
    let cursor = 0;
    const initial: Preview = {
      id,
      text: "",
      activity: "",
      status: "queued",
      reconnecting: false,
    };
    setPreview(initial);
    function connect() {
      source = runEvents(projectId, initial.id, cursor);
      source.onopen = () =>
        setPreview((p) =>
          p?.id === initial.id ? { ...p, reconnecting: false } : p,
        );
      source.onerror = () => {
        setPreview((p) =>
          p?.id === initial.id ? { ...p, reconnecting: true } : p,
        );
        // Browsers retry transport drops, but close permanently on some HTTP errors.
        if (source.readyState === EventSource.CLOSED)
          retry = window.setTimeout(connect, 3000);
      };
      source.onmessage = (event) => {
        const seq = Number(event.lastEventId);
        if (seq <= cursor) return;
        cursor = seq;
        const { kind, value } = JSON.parse(event.data);
        setPreview((previous) => {
          const p = previous?.id === initial.id ? previous : initial;
          if (kind === "delta") return { ...p, text: p.text + value };
          if (kind === "activity") return { ...p, activity: value };
          return { ...p, status: value };
        });
        if (kind === "status" && !activeStatus(value)) {
          source.close();
          reloadChat();
        }
      };
    }
    connect();
    return () => {
      window.clearTimeout(retry);
      source.close();
    };
  }, [id, active, projectId]);

  function follow(next: AgentRun) {
    setAccepted(next);
    if (!activeStatus(next.status)) reload();
  }

  return {
    run,
    active,
    preview: active && preview?.id === id ? preview : undefined,
    follow,
  };
}

export function RunProgress({ live }: { live: ReturnType<typeof useChatRun> }) {
  const end = useRef<HTMLDivElement>(null);
  const { run, active, preview } = live;
  // biome-ignore lint/correctness/useExhaustiveDependencies: Follow updates only when the reader is near the bottom.
  useEffect(() => {
    const log = end.current?.closest('[role="log"]');
    if (log && log.scrollHeight - log.scrollTop - log.clientHeight < 160)
      log.scrollTop = log.scrollHeight;
  }, [preview?.text, preview?.activity]);
  if (!run) return null;
  if (!active)
    return run.error ? (
      <p className="agent-error" role="alert">
        {run.error}
      </p>
    ) : null;
  const status = preview?.status ?? run.status;
  const activity = preview?.reconnecting
    ? "Reconnecting…"
    : status === "publishing"
      ? "Publishing changes…"
      : status === "queued"
        ? "Queued…"
        : !activeStatus(status)
          ? "Loading result…"
          : (preview?.activity ?? "") || "Working…";
  return (
    <div className="grid gap-3" ref={end}>
      <p className="max-w-[90%] justify-self-end rounded-xl bg-emerald-50 px-4 py-3 text-sm whitespace-pre-wrap wrap-anywhere dark:bg-emerald-950">
        {run.message}
      </p>
      <p role="status" className="text-xs text-stone-600 dark:text-stone-400">
        {activity}
      </p>
      {preview?.text && (
        <div className="workflow-card">
          <TaskMarkdown>{preview.text}</TaskMarkdown>
        </div>
      )}
    </div>
  );
}
