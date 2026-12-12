import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useSessionChat } from "@/shared/hooks/use-session-chat";

afterEach(cleanup);
it("ignores a late response after switching sessions", async () => {
  const first = Promise.withResolvers<{ session: { id: number } }>();
  const notify = vi.fn();
  const load = vi.fn((_projectId: number, id: number) =>
    id === 1 ? first.promise : Promise.resolve({ session: { id } }),
  );
  const { result, rerender } = renderHook(
    ({ id }) => useSessionChat(1, id, load, notify),
    { initialProps: { id: 1 } },
  );
  rerender({ id: 2 });
  await waitFor(() => expect(result.current.chat?.session.id).toBe(2));
  await act(async () => first.resolve({ session: { id: 1 } }));
  expect(result.current.chat?.session.id).toBe(2);
  expect(notify).toHaveBeenCalledTimes(1);
});
