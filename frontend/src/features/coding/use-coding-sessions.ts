import { useEffect, useState } from "react";
import {
  type CodingSession,
  createCodingSession,
  listCodingSessions,
} from "@/features/coding/api";
import { rememberSession } from "@/workspace/workspace-navigation";

export function useCodingSessions(
  projectId: number,
  initialSessionId?: number,
) {
  const [sessions, setSessions] = useState<CodingSession[]>([]);
  const [sessionId, setSessionId] = useState<number | undefined>(
    initialSessionId,
  );
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!loading) return;
    const controller = new AbortController();
    listCodingSessions(projectId, controller.signal)
      .then((saved) => {
        if (!controller.signal.aborted) {
          setSessions(saved);
          setSessionId((id) => id ?? saved[0]?.id);
        }
      })
      .catch((reason: Error) => {
        if (!controller.signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [projectId, loading]);

  useEffect(() => {
    if (sessionId) rememberSession(projectId, "coding", sessionId);
  }, [projectId, sessionId]);

  async function newSession() {
    setCreating(true);
    setError("");
    try {
      const session = await createCodingSession(projectId);
      setSessions((current) => [session, ...current]);
      setSessionId(session.id);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not create a session.",
      );
    } finally {
      setCreating(false);
    }
  }

  function reloadSessions() {
    setError("");
    setLoading(true);
  }

  function updateSession(updated: CodingSession) {
    setSessions((current) =>
      current.map((session) => (session.id === updated.id ? updated : session)),
    );
  }

  return {
    sessions,
    updateSession,
    sessionId,
    setSessionId,
    loading,
    reloadSessions,
    creating,
    error,
    newSession,
  };
}
