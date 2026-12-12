import { useEffect, useState } from "react";
import {
  getRequirementsTask,
  type RequirementsTask,
  type TaskStatus,
  updateRequirementsStatus,
} from "@/features/tickets/api";
import { TaskDetail } from "@/features/tickets/project-task-detail";

type DetailState =
  | { status: "loading" }
  | { status: "loaded"; task: RequirementsTask }
  | { status: "error"; message: string };

export function BoardTicketDetail({
  projectId,
  ticketId,
  onOpenTask,
  onTaskUpdated,
}: {
  projectId: number;
  ticketId: number;
  onOpenTask: (id: number) => void;
  onTaskUpdated: (task: RequirementsTask) => void;
}) {
  const [detail, setDetail] = useState<DetailState>({ status: "loading" });
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const loading = detail.status === "loading";

  useEffect(() => {
    if (!loading) return;
    const controller = new AbortController();
    getRequirementsTask(projectId, ticketId, controller.signal)
      .then((task) => {
        if (!controller.signal.aborted) setDetail({ status: "loaded", task });
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted)
          setDetail({ status: "error", message: error.message });
      });
    return () => controller.abort();
  }, [projectId, ticketId, loading]);

  async function changeStatus(status: TaskStatus) {
    if (detail.status !== "loaded" || saving || detail.task.status === status)
      return;
    setSaving(true);
    setSaveError("");
    try {
      const task = await updateRequirementsStatus(
        projectId,
        detail.task,
        status,
      );
      setDetail({ status: "loaded", task });
      onTaskUpdated(task);
    } catch (error) {
      setSaveError(
        error instanceof Error ? error.message : "Could not update status.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="min-h-0 overflow-y-auto overscroll-contain p-4">
      {detail.status === "loading" && (
        <p role="status">Loading ticket #{ticketId}…</p>
      )}
      {detail.status === "error" && (
        <div className="space-y-2">
          <p role="alert" className="agent-error">
            {detail.message}
          </p>
          <button
            type="button"
            className="agent-secondary"
            onClick={() => setDetail({ status: "loading" })}
          >
            Retry
          </button>
        </div>
      )}
      {saving && <p role="status">Saving status…</p>}
      {saveError && (
        <div className="mb-3 space-y-2">
          <p role="alert" className="agent-error">
            {saveError}
          </p>
          <button
            type="button"
            className="agent-secondary"
            onClick={() => {
              setSaveError("");
              setDetail({ status: "loading" });
            }}
          >
            Reload ticket
          </button>
        </div>
      )}
      {detail.status === "loaded" && (
        <TaskDetail
          task={detail.task}
          disabled={saving}
          onOpenTask={onOpenTask}
          onStatusChange={
            detail.task.ticket_type === "story" ? changeStatus : undefined
          }
        />
      )}
    </div>
  );
}
