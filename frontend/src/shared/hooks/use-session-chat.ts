import { useEffect, useEffectEvent, useState } from "react";

export function useSessionChat<T extends { session: { id: number } }>(
  projectId: number,
  sessionId: number | undefined,
  load: (
    projectId: number,
    sessionId: number,
    signal: AbortSignal,
  ) => Promise<T>,
  onLoaded: (chat: T) => void,
) {
  const [saved, setChat] = useState<T>();
  const [chatError, setChatError] = useState("");
  const [version, setVersion] = useState(0);
  const notify = useEffectEvent(onLoaded);

  // biome-ignore lint/correctness/useExhaustiveDependencies: Incrementing version retries the same session.
  useEffect(() => {
    setChatError("");
    if (sessionId === undefined) return;
    const controller = new AbortController();
    load(projectId, sessionId, controller.signal)
      .then((chat) => {
        if (controller.signal.aborted) return;
        setChat(chat);
        notify(chat);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setChatError(error.message);
      });
    return () => controller.abort();
  }, [projectId, sessionId, load, version]);

  function reloadChat() {
    setChatError("");
    setVersion((v) => v + 1);
  }
  return {
    chat: saved?.session.id === sessionId ? saved : undefined,
    setChat,
    chatError,
    reloadChat,
  };
}
