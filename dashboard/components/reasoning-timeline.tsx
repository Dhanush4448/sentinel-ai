"use client";

import { CheckCircle2, CircleDashed, Loader2, XCircle } from "lucide-react";

interface ReasoningTimelineProps {
  thoughtTrace: string[];
  status: "ANALYZED" | "VERIFIED" | "PR_CREATED" | "MERGED" | "FAILED";
}

function stepIcon(step: string, finalStatus: ReasoningTimelineProps["status"]) {
  const normalized = step.toLowerCase();
  if (normalized.includes("failed") || finalStatus === "FAILED") {
    return <XCircle className="h-4 w-4 text-danger" />;
  }
  if (normalized.includes("success") || normalized.includes("created")) {
    return <CheckCircle2 className="h-4 w-4 text-primary" />;
  }
  if (normalized.includes("start") || normalized.includes("analy")) {
    return <Loader2 className="h-4 w-4 animate-spin text-warning" />;
  }
  return <CircleDashed className="h-4 w-4 text-muted" />;
}

export function ReasoningTimeline({
  thoughtTrace,
  status
}: ReasoningTimelineProps) {
  if (!thoughtTrace.length) {
    return (
      <div className="rounded-lg border bg-surface p-4 text-sm text-muted">
        No thought trace available for this remediation attempt.
      </div>
    );
  }

  return (
    <div className="rounded-xl border bg-surface p-4">
      <h3 className="mb-4 text-sm font-semibold uppercase tracking-wide text-muted">
        Reasoning Timeline
      </h3>
      <ol className="space-y-3">
        {thoughtTrace.map((step, index) => (
          <li key={`${step}-${index}`} className="flex items-start gap-3">
            <div className="mt-0.5">{stepIcon(step, status)}</div>
            <div className="text-sm text-foreground">{step}</div>
          </li>
        ))}
      </ol>
    </div>
  );
}
