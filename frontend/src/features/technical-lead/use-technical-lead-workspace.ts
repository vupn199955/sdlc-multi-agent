import { type SubmitEvent, useEffect, useRef, useState } from "react";
import { useChatRun } from "@/features/runs/chat-run";
import {
  applyTechnicalReview,
  createTechnicalLeadSession,
  getTechnicalLeadChat,
  listTechnicalLeadSessions,
  runTechnicalReview,
  selectTechnicalLeadStory,
  sendTechnicalLeadMessage,
  type TechnicalLeadSession,
} from "@/features/technical-lead/api";
import {
  getRequirementsTask,
  listRequirementsTasks,
  type RequirementsTask,
  type RequirementsTaskSummary,
} from "@/features/tickets/api";
import { useSessionChat } from "@/shared/hooks/use-session-chat";
import { rememberSession } from "@/workspace/workspace-navigation";

export function useTechnicalLeadWorkspace(
  projectId: number,
  initialSessionId?: number,
) {
  const [sessions, setSessions] = useState<TechnicalLeadSession[]>();
  const [stories, setStories] = useState<RequirementsTaskSummary[]>();
  const [sessionId, setSessionId] = useState<number | undefined>(
    initialSessionId,
  );
  const [ticket, setTicket] = useState<RequirementsTask>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState<
    "create" | "load" | "send" | "review" | "apply" | "ticket"
  >();
  const [listError, setListError] = useState("");
  const [actionError, setActionError] = useState("");
  const [listVersion, setListVersion] = useState(0);
  const log = useRef<HTMLDivElement>(null);
  const {
    chat: current,
    chatError,
    reloadChat,
    setChat,
  } = useSessionChat(projectId, sessionId, getTechnicalLeadChat, (saved) => {
    setSessions((items) =>
      items?.map((item) =>
        item.id === saved.session.id ? saved.session : item,
      ),
    );
  });
  const story = current?.story;
  const turns = current?.turns;

  const live = useChatRun(
    projectId,
    sessionId,
    current?.latest_run,
    reloadChat,
  );
  const running = Boolean(busy) || live.active;

  useEffect(() => {
    if (sessionId) rememberSession(projectId, "technicalLead", sessionId);
  }, [projectId, sessionId]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: Reloads increment the request version.
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      listTechnicalLeadSessions(projectId, controller.signal),
      listRequirementsTasks(projectId, controller.signal),
    ])
      .then(([saved, tasks]) => {
        if (controller.signal.aborted) return;
        setSessions(saved);
        setSessionId((id) => id ?? saved[0]?.id);
        setStories(tasks.filter((task) => task.parent_task_id === null));
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setListError(error.message);
      });
    return () => controller.abort();
  }, [projectId, listVersion]);

  useEffect(() => {
    if (
      (turns?.length || busy === "send" || busy === "review") &&
      log.current
    ) {
      log.current.scrollTop = log.current.scrollHeight;
    }
  }, [turns?.length, busy]);

  function chooseSession(id: number) {
    if (id === sessionId) return;
    setSessionId(id);
    setTicket(undefined);
    setMessage("");
    setActionError("");
  }

  async function runAction(
    action: NonNullable<typeof busy>,
    work: () => Promise<void>,
  ) {
    if (busy) return;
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
      if (
        action === "load" ||
        action === "send" ||
        action === "review" ||
        action === "apply"
      )
        reloadChat();
    } finally {
      setBusy(undefined);
    }
  }

  function reloadSessions() {
    setListError("");
    setListVersion((v) => v + 1);
  }

  function newSession() {
    void runAction("create", async () => {
      const created = await createTechnicalLeadSession(projectId);
      setSessions((items) => [created, ...(items ?? [])]);
      chooseSession(created.id);
    });
  }

  function loadStory(id: number) {
    if (sessionId === undefined || !id) return;
    void runAction("load", async () => {
      const saved = await selectTechnicalLeadStory(projectId, sessionId, id);
      setChat(saved);
      setTicket(undefined);
      setSessions((items) =>
        items?.map((item) => (item.id === sessionId ? saved.session : item)),
      );
    });
  }

  function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sessionId === undefined || !story || !message.trim()) return;
    void runAction("send", async () => {
      live.follow(
        await sendTechnicalLeadMessage(projectId, sessionId, message.trim()),
      );
      setMessage("");
    });
  }

  function review() {
    if (sessionId === undefined || !story) return;
    void runAction("review", async () => {
      live.follow(await runTechnicalReview(projectId, sessionId));
    });
  }

  function apply(turnId: number) {
    if (sessionId === undefined) return;
    void runAction("apply", async () => {
      await applyTechnicalReview(projectId, sessionId, turnId);
      setChat(await getTechnicalLeadChat(projectId, sessionId));
    });
  }

  function openTask(id: number) {
    if (id === story?.id) {
      setTicket(undefined);
      return;
    }
    void runAction("ticket", async () =>
      setTicket(await getRequirementsTask(projectId, id)),
    );
  }

  const detail = ticket ?? story;
  const locked = Boolean(turns?.length) || live.active;
  const reviews = (turns ?? [])
    .flatMap((turn) =>
      turn.review ? [{ id: turn.id, review: turn.review }] : [],
    )
    .reverse();
  const composerDisabled = running || !story || Boolean(chatError);

  return {
    sessions,
    stories,
    sessionId,
    message,
    setMessage,
    busy,
    listError,
    chatError,
    actionError,
    log,
    current,
    story,
    turns,
    live,
    running,
    chooseSession,
    reloadChat,
    reloadSessions,
    newSession,
    loadStory,
    send,
    review,
    apply,
    openTask,
    detail,
    locked,
    reviews,
    composerDisabled,
  };
}
