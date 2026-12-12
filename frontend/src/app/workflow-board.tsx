import {
  createContext,
  type KeyboardEvent,
  type ReactNode,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";

type Lane = "context" | "conversation" | "output";
const laneOrder: Lane[] = ["context", "conversation", "output"];
const laneIcons: Record<Lane, string> = {
  context: "M3 5h6l2 2h10v12H3z",
  conversation: "M4 4h16v12H9l-5 4z",
  output: "m12 3 9 5-9 5-9-5z M3 12l9 5 9-5 M3 16l9 5 9-5",
};

const LaneNavigation = createContext<
  ((lane: Lane, targetId?: string) => void) | null
>(null);

export function LaneLink({
  lane,
  targetId,
  children,
  onClick,
  disabled,
}: {
  lane: Lane;
  targetId?: string;
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
}) {
  const open = useContext(LaneNavigation);
  return (
    <button
      type="button"
      className="workflow-link"
      disabled={disabled}
      onClick={() => {
        open?.(lane, targetId);
        onClick?.();
      }}
    >
      {children}
      <span aria-hidden="true"> →</span>
    </button>
  );
}

export function WorkflowBoard({
  contextLabel,
  context,
  children,
  outputLabel,
  output,
}: {
  contextLabel: string;
  context: ReactNode;
  children: ReactNode;
  outputLabel: string;
  output: ReactNode;
}) {
  const board = useRef<HTMLDivElement>(null);
  const id = useId();
  const [active, setActive] = useState<Lane>("conversation");
  const [wide, setWide] = useState(false);

  useEffect(() => {
    const pane = board.current?.closest("main");
    if (!pane) return;
    const measure = () => setWide(pane.getBoundingClientRect().width >= 960);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(pane, { box: "border-box" });
    return () => observer.disconnect();
  }, []);

  function open(lane: Lane, targetId?: string) {
    flushSync(() => setActive(lane));
    const target = document.getElementById(targetId ?? `${id}-${lane}`);
    target?.focus();
    target?.scrollIntoView({ block: "nearest" });
  }

  function navigate(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const nextIndex: Record<string, number> = {
      ArrowRight: (index + 1) % 3,
      ArrowLeft: (index + 2) % 3,
      Home: 0,
      End: 2,
    };
    const next = laneOrder[nextIndex[event.key]];
    if (!next) return;
    event.preventDefault();
    setActive(next);
    document.getElementById(`${id}-tab-${next}`)?.focus();
  }

  const labels = {
    context: contextLabel,
    conversation: "Conversation",
    output: outputLabel,
  };
  const content = { context, conversation: children, output };
  return (
    <LaneNavigation.Provider value={open}>
      <div ref={board}>
        {!wide && (
          <div
            role="tablist"
            aria-label="Workflow lanes"
            className="workflow-tabs"
          >
            {laneOrder.map((lane, index) => (
              <button
                key={lane}
                id={`${id}-tab-${lane}`}
                type="button"
                role="tab"
                aria-selected={active === lane}
                aria-controls={`${id}-${lane}`}
                tabIndex={active === lane ? 0 : -1}
                onClick={() => setActive(lane)}
                onKeyDown={(e) => navigate(e, index)}
              >
                {labels[lane]}
              </button>
            ))}
          </div>
        )}
        <div
          className={
            wide
              ? "grid grid-cols-[minmax(0,1fr)_minmax(0,1.65fr)_minmax(0,1.1fr)] gap-3"
              : "grid"
          }
        >
          {laneOrder.map((lane) => (
            <section
              key={lane}
              id={`${id}-${lane}`}
              role={wide ? "region" : "tabpanel"}
              aria-labelledby={
                wide ? `${id}-heading-${lane}` : `${id}-tab-${lane}`
              }
              hidden={!wide && active !== lane}
              tabIndex={wide ? -1 : 0}
              className="workflow-lane"
            >
              <h2 id={`${id}-heading-${lane}`} className="workflow-heading">
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  className="size-5 text-emerald-700 dark:text-emerald-400"
                >
                  <path d={laneIcons[lane]} />
                </svg>
                {labels[lane]}
              </h2>
              <div
                className={
                  lane === "conversation" ? "workflow-chat" : "workflow-cards"
                }
              >
                {content[lane]}
              </div>
            </section>
          ))}
        </div>
      </div>
    </LaneNavigation.Provider>
  );
}
