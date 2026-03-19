"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ExternalLink,
  GitPullRequest,
  Loader2,
  ShieldAlert,
  ShieldCheck
} from "lucide-react";

import { approveRemediation, getRemediationHistory } from "@/lib/api";
import { RemediationHistoryItem } from "@/lib/types";
import { PRDiffView } from "@/components/pr-diff-view";
import { ReasoningTimeline } from "@/components/reasoning-timeline";

function statusBadge(status: RemediationHistoryItem["status"]) {
  const styles: Record<RemediationHistoryItem["status"], string> = {
    ANALYZED: "bg-warning/20 text-warning",
    VERIFIED: "bg-primary/20 text-primary",
    PR_CREATED: "bg-primary/20 text-primary",
    MERGED: "bg-primary/20 text-primary",
    FAILED: "bg-danger/20 text-danger"
  };
  return (
    <span className={`rounded-full px-2 py-1 text-xs font-semibold ${styles[status]}`}>
      {status}
    </span>
  );
}

export function RemediationFeed() {
  const [items, setItems] = useState<RemediationHistoryItem[]>([]);
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [approveMessage, setApproveMessage] = useState<string | null>(null);
  const [approving, setApproving] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  async function load(showSpinner = false) {
    if (showSpinner) {
      setLoading(true);
    }
    setError(null);
    try {
      const history = await getRemediationHistory();
      setItems(history);
      setLastUpdated(new Date());
      if (history.length > 0) {
        setSelectedTraceId((prev) => prev ?? history[0].trace_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      if (showSpinner) {
        setLoading(false);
      }
    }
  }

  useEffect(() => {
    void load(true);
    const interval = window.setInterval(() => {
      void load(false);
    }, 10_000);
    return () => window.clearInterval(interval);
    // Intentionally empty deps: stable polling lifecycle.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selected = useMemo(
    () => items.find((item) => item.trace_id === selectedTraceId) ?? null,
    [items, selectedTraceId]
  );

  async function onApprove(traceId: string) {
    setApproveMessage(null);
    setApproving(true);
    try {
      const response = await approveRemediation(traceId);
      setApproveMessage(`${response.status}: ${response.message}`);
      await load(false);
    } catch (e) {
      setApproveMessage(e instanceof Error ? e.message : "Approval failed");
    } finally {
      setApproving(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_1fr]">
      <section className="rounded-xl border bg-surface p-4">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold">Remediation Feed</h2>
            <p className="text-xs text-muted">
              Last updated: {lastUpdated ? lastUpdated.toLocaleTimeString() : "never"}
            </p>
          </div>
          <ShieldCheck className="h-4 w-4 text-primary" />
        </div>
        {loading && <p className="text-sm text-muted">Loading remediation history...</p>}
        {error && <p className="text-sm text-danger">{error}</p>}
        {!loading && !items.length && (
          <p className="text-sm text-muted">No remediation attempts recorded yet.</p>
        )}
        <ul className="space-y-3">
          {items.map((item) => (
            <li
              key={item.trace_id}
              className={`cursor-pointer rounded-lg border p-3 transition hover:border-primary ${
                selectedTraceId === item.trace_id ? "border-primary" : "border-border"
              }`}
              onClick={() => setSelectedTraceId(item.trace_id)}
            >
              <div className="mb-1 flex items-center justify-between">
                <span className="truncate text-xs text-muted">{item.trace_id}</span>
                {statusBadge(item.status)}
              </div>
              <div className="flex items-center gap-2 text-sm">
                {item.status === "FAILED" ? (
                  <ShieldAlert className="h-4 w-4 text-danger" />
                ) : (
                  <GitPullRequest className="h-4 w-4 text-primary" />
                )}
                <span>
                  {item.pr_number ? `PR #${item.pr_number}` : "No PR"}
                </span>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-6">
        {selected ? (
          <>
            <div className="rounded-xl border bg-surface p-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-semibold">Remediation Details</h2>
                {statusBadge(selected.status)}
              </div>
              <p className="mb-2 text-sm text-muted">
                Trace ID: <span className="text-foreground">{selected.trace_id}</span>
              </p>
              {selected.pr_url ? (
                <a
                  href={selected.pr_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
                >
                  Open Pull Request <ExternalLink className="h-3.5 w-3.5" />
                </a>
              ) : (
                <p className="text-sm text-muted">PR URL not available.</p>
              )}
              <div className="mt-4">
                <button
                  type="button"
                  disabled={approving}
                  onClick={() => onApprove(selected.trace_id)}
                  className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-sm font-medium text-black hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {approving ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Merging...
                    </>
                  ) : (
                    "Approve / Merge"
                  )}
                </button>
                {approveMessage && (
                  <p className="mt-2 text-xs text-muted">{approveMessage}</p>
                )}
              </div>
            </div>
            <ReasoningTimeline
              thoughtTrace={selected.thought_trace ?? []}
              status={selected.status}
            />
            <PRDiffView patch={selected.patch_unified_diff} />
          </>
        ) : (
          <div className="rounded-xl border bg-surface p-6 text-sm text-muted">
            Select a remediation from the feed to inspect reasoning and diff output.
          </div>
        )}
      </section>
    </div>
  );
}
