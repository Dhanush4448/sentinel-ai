export type RemediationStatus =
  | "ANALYZED"
  | "VERIFIED"
  | "PR_CREATED"
  | "MERGED"
  | "FAILED";

export interface RemediationHistoryItem {
  trace_id: string;
  status: RemediationStatus;
  pr_url: string | null;
  pr_number: number | null;
  patch_unified_diff: string | null;
  thought_trace: string[];
  created_at: string;
}

export interface ApproveRemediationResponse {
  trace_id: string;
  status: "APPROVED" | "REJECTED" | "PENDING";
  message: string;
}
