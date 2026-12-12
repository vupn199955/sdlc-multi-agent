import type { ReactNode } from "react";

export function WorkspacePane({
  title,
  children,
  label,
  repository,
  className,
}: {
  title: string;
  children: ReactNode;
  label: string;
  repository?: string;
  className?: string;
}) {
  return (
    <main className="min-w-0 flex-1 bg-white p-4 md:col-start-2 md:row-span-2 md:row-start-1 md:border-l md:border-stone-200 md:p-6 dark:bg-stone-950 dark:md:border-stone-800">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          {title}
        </h1>
        {repository && (
          <p className="mt-1.5 font-mono text-xs wrap-anywhere text-stone-600 dark:text-stone-400">
            {repository}
          </p>
        )}
      </header>
      <section aria-label={label} className={className}>
        {children}
      </section>
    </main>
  );
}
