import { type SubmitEvent, useEffect, useRef, useState } from "react";
import {
  applyRequirementsProposal,
  createRequirementsSession,
  getRequirementsChat,
  listRequirementsSessions,
  type RequirementsSession,
  sendRequirementsMessage,
} from "@/features/requirements/api";
import { useChatRun } from "@/features/runs/chat-run";
import {
  getRequirementsTask,
  listRequirementsTasks,
  type RequirementsTask,
  type RequirementsTaskSummary,
  type TaskStatus,
  updateRequirementsStatus,
} from "@/features/tickets/api";
import { useSessionChat } from "@/shared/hooks/use-session-chat";
import { rememberSession } from "@/workspace/workspace-navigation";

function isUserStory(ticket: RequirementsTaskSummary) {
  return ticket.ticket_type === "story" && ticket.parent_task_id === null;
}

export function useRequirementsWorkspace(
  projectId: number,
  initialSessionId?: number,
  initialTaskId?: number,
) {
  const [sessions, setSessions] = useState<RequirementsSession[]>();
  const [sessionId, setSessionId] = useState<number | undefined>(
    initialSessionId,
  );
  const [sessionError, setSessionError] = useState("");
  const [sessionsVersion, setSessionsVersion] = useState(0);
  const [stories, setStories] = useState<RequirementsTaskSummary[]>();
  const [taskId, setTaskId] = useState<number | undefined>(initialTaskId);
  const [task, setTask] = useState<RequirementsTask>();
  const [tasksError, setTasksError] = useState("");
  const [taskError, setTaskError] = useState("");
  const [tasksVersion, setTasksVersion] = useState(0);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState<"create" | "send" | "apply" | "status">();
  const [actionError, setActionError] = useState("");
  const log = useRef<HTMLDivElement>(null);
  const selectionSession = useRef<number | undefined>(
    initialTaskId ? initialSessionId : undefined,
  );
  const selectedTask = task?.id === taskId ? task : undefined;

  const {
    chat: currentChat,
    chatError,
    reloadChat,
  } = useSessionChat(projectId, sessionId, getRequirementsChat, (saved) => {
    if (selectionSession.current !== sessionId) {
      selectionSession.current = sessionId;
      setTaskId(saved.latest_run?.ticket_id ?? undefined);
      setTaskError("");
    }
    setSessions((current) =>
      current?.map((item) =>
        item.id === saved.session.id ? saved.session : item,
      ),
    );
  });
  const live = useChatRun(
    projectId,
    sessionId,
    currentChat?.latest_run,
    reloadChat,
  );
  const running = Boolean(busy) || live.active;

  useEffect(() => {
    if (sessionId)
      rememberSession(projectId, "requirements", sessionId, taskId);
  }, [projectId, sessionId, taskId]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: A reload increments the request version.
  useEffect(() => {
    const controller = new AbortController();
    listRequirementsSessions(projectId, controller.signal)
      .then((saved) => {
        if (controller.signal.aborted) return;
        setSessions(saved);
        setSessionId((current) => current ?? saved[0]?.id);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setSessionError(error.message);
      });
    return () => controller.abort();
  }, [projectId, sessionsVersion]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: A reload increments the request version.
  useEffect(() => {
    const controller = new AbortController();
    listRequirementsTasks(projectId, controller.signal)
      .then((saved) => {
        if (!controller.signal.aborted) setStories(saved.filter(isUserStory));
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setTasksError(error.message);
      });
    return () => controller.abort();
  }, [projectId, tasksVersion]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: A reload increments the request version.
  useEffect(() => {
    if (taskId === undefined) return;
    const controller = new AbortController();
    getRequirementsTask(projectId, taskId, controller.signal)
      .then((saved) => {
        if (controller.signal.aborted) return;
        if (isUserStory(saved)) {
          setTask(saved);
        } else {
          setTask(undefined);
          setTaskId(undefined);
          setTaskError("");
        }
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setTaskError(error.message);
      });
    return () => controller.abort();
  }, [projectId, taskId, tasksVersion]);

  useEffect(() => {
    if ((currentChat?.turns.length || busy === "send") && log.current) {
      log.current.scrollTop = log.current.scrollHeight;
    }
  }, [currentChat?.turns.length, busy]);

  function selectSession(id: number) {
    if (id === sessionId) return;
    setSessionId(id);
    setTaskId(undefined);
    setTaskError("");
    setActionError("");
    setDraft("");
  }

  function selectTask(id?: number) {
    setTaskId(id);
    setTaskError("");
  }

  function reloadTasks() {
    setTasksError("");
    setTaskError("");
    setTasksVersion((current) => current + 1);
  }

  async function runAction(
    action: NonNullable<typeof busy>,
    work: () => Promise<void>,
  ) {
    setBusy(action);
    setActionError("");
    try {
      await work();
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : "The request failed. Try again.",
      );
      if (action === "send" || action === "apply") reloadChat();
      if (action === "status" || action === "apply") reloadTasks();
    } finally {
      setBusy(undefined);
    }
  }

  function reloadSessions() {
    setSessionError("");
    setSessionsVersion((v) => v + 1);
  }

  function newSession() {
    void runAction("create", async () => {
      const created = await createRequirementsSession(projectId);
      setSessions((current) => [created, ...(current ?? [])]);
      selectSession(created.id);
    });
  }

  function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = draft.trim();
    if (
      running ||
      !currentChat ||
      sessionId === undefined ||
      !message ||
      (taskId !== undefined && !selectedTask)
    )
      return;
    void runAction("send", async () => {
      const saved = await sendRequirementsMessage(
        projectId,
        sessionId,
        message,
        taskId,
      );
      live.follow(saved);
      setDraft("");
    });
  }

  function apply(turnId: number) {
    if (sessionId === undefined || running) return;
    void runAction("apply", async () => {
      const saved = await applyRequirementsProposal(
        projectId,
        sessionId,
        turnId,
      );
      selectTask(isUserStory(saved) ? saved.id : undefined);
      reloadTasks();
      reloadChat();
    });
  }

  function changeStatus(status: TaskStatus) {
    if (!selectedTask || selectedTask.status === status || running) return;
    void runAction("status", async () => {
      const updated = await updateRequirementsStatus(
        projectId,
        selectedTask,
        status,
      );
      setTask(updated);
      setStories((current) =>
        current?.map((item) => (item.id === updated.id ? updated : item)),
      );
    });
  }

  const proposals = (currentChat?.turns ?? [])
    .flatMap((turn) =>
      turn.proposal ? [{ id: turn.id, proposal: turn.proposal }] : [],
    )
    .reverse();
  const composerDisabled =
    running ||
    !currentChat ||
    Boolean(chatError) ||
    (taskId !== undefined && !selectedTask);

  return {
    sessions,
    sessionId,
    sessionError,
    chatError,
    stories,
    taskId,
    tasksError,
    taskError,
    draft,
    setDraft,
    busy,
    actionError,
    log,
    currentChat,
    selectedTask,
    live,
    running,
    selectSession,
    selectTask,
    reloadChat,
    reloadTasks,
    reloadSessions,
    newSession,
    send,
    apply,
    changeStatus,
    proposals,
    composerDisabled,
  };
}
