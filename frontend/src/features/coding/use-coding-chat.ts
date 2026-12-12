import {
  type SubmitEvent,
  useEffect,
  useEffectEvent,
  useRef,
  useState,
} from "react";
import {
  type ChatMessage,
  type CodingSession,
  getCodingSession,
  retryCodingPublish,
  sendCodingMessage,
} from "@/features/coding/api";
import type { AgentRun } from "@/features/runs/api";
import { useChatRun } from "@/features/runs/chat-run";
import { getRequirementsTask } from "@/features/tickets/api";
export type CodingChatInput = {
  projectId: number;
  sessionId?: number;
  savedSession: CodingSession | undefined;
  onSessionUpdate: (session: CodingSession) => void;
};

export function useCodingChat({
  projectId,
  sessionId,
  savedSession,
  onSessionUpdate,
}: CodingChatInput) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [session, setSession] = useState(savedSession);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [sendError, setSendError] = useState("");
  const [publishError, setPublishError] = useState("");
  const [publishing, setPublishing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [savedRun, setSavedRun] = useState<AgentRun | null>(null);
  const [chatVersion, setChatVersion] = useState(0);
  const live = useChatRun(projectId, sessionId, savedRun, () =>
    setChatVersion((v) => v + 1),
  );
  const running = submitting || publishing || live.active;
  const initialized = useRef(false);
  const onUpdate = useEffectEvent(onSessionUpdate);
  const log = useRef<HTMLDivElement>(null);
  const canRetry = session?.can_retry_publishing === true;
  const readOnly = session?.read_only === true;
  const composerDisabled = loading || Boolean(loadError) || canRetry || running;

  // biome-ignore lint/correctness/useExhaustiveDependencies: Reload when the run finishes or the user retries.
  useEffect(() => {
    if (sessionId === undefined) return;
    const controller = new AbortController();
    getCodingSession(projectId, sessionId, controller.signal)
      .then(async (chat) => {
        if (!controller.signal.aborted) {
          setLoadError("");
          setMessages(chat.messages);
          setSession(chat.session);
          onUpdate(chat.session);
          setSavedRun(chat.latest_run);
          if (
            !initialized.current &&
            chat.session.ticket_id &&
            !chat.latest_run &&
            !chat.messages.length
          ) {
            const ticket = await getRequirementsTask(
              projectId,
              chat.session.ticket_id,
              controller.signal,
            );
            if (controller.signal.aborted) return;
            const parent = ticket.parent_task_id
              ? `Parent story #${ticket.parent_task_id}\n\n`
              : "";
            const brief = `# ${ticket.title}\n\n${parent}${ticket.body_markdown}`;
            setDraft(brief);
          }
          initialized.current = true;
        }
      })
      .catch((reason: Error) => {
        if (!controller.signal.aborted) setLoadError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [projectId, sessionId, chatVersion]);

  useEffect(() => {
    if ((messages.length > 0 || running) && log.current) {
      log.current.scrollTop = log.current.scrollHeight;
    }
  }, [messages.length, running]);

  async function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = draft.trim();
    if (sessionId === undefined || !message || composerDisabled || readOnly)
      return;

    setSubmitting(true);
    setSendError("");
    try {
      const chat = await sendCodingMessage(projectId, sessionId, message);
      live.follow(chat);
      setDraft("");
    } catch (reason) {
      setSendError(
        reason instanceof Error
          ? reason.message
          : "Could not send the message.",
      );
      setLoadError("");
      setChatVersion((v) => v + 1);
    } finally {
      setSubmitting(false);
    }
  }

  function reloadChat() {
    setLoading(true);
    setChatVersion((v) => v + 1);
    setLoadError("");
  }

  async function retryPublishing() {
    if (sessionId === undefined || running || !canRetry) return;
    setPublishing(true);
    setSubmitting(true);
    setPublishError("");
    try {
      const updated = await retryCodingPublish(projectId, sessionId);
      live.follow(updated);
    } catch (reason) {
      setPublishError(
        reason instanceof Error
          ? reason.message
          : "Could not retry publishing.",
      );
    } finally {
      setPublishing(false);
      setSubmitting(false);
    }
  }

  return {
    messages,
    session,
    draft,
    setDraft,
    loading,
    loadError,
    sendError,
    publishError,
    publishing,
    live,
    running,
    log,
    canRetry,
    readOnly,
    composerDisabled,
    send,
    reloadChat,
    retryPublishing,
  };
}
