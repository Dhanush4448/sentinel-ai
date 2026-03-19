"use client";

interface PRDiffViewProps {
  patch: string | null;
}

export function PRDiffView({ patch }: PRDiffViewProps) {
  return (
    <div className="rounded-xl border bg-surface p-4">
      <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">
        PR Diff View
      </h3>
      <pre className="max-h-80 overflow-auto rounded-md bg-black/40 p-3 text-xs leading-relaxed text-foreground">
        <code>{patch || "No patch available for this remediation record."}</code>
      </pre>
    </div>
  );
}
