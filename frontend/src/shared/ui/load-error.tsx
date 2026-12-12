export function LoadError({
  message,
  retry,
}: {
  message: string;
  retry: () => void;
}) {
  return (
    <div className="space-y-2 p-3">
      <p className="agent-error" role="alert">
        {message}
      </p>
      <button className="agent-secondary" type="button" onClick={retry}>
        Reload
      </button>
    </div>
  );
}
