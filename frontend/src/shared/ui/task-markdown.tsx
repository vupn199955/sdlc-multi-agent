import Markdown from "react-markdown";

export function TaskMarkdown({ children }: { children: string }) {
  return (
    <div className="task-markdown">
      <Markdown skipHtml disallowedElements={["img"]}>
        {children}
      </Markdown>
    </div>
  );
}
