import { ApproveRemediationResponse, RemediationHistoryItem } from "@/lib/types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8080";

export async function getRemediationHistory(
  token?: string
): Promise<RemediationHistoryItem[]> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json"
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}/v1/remediation/remediations`, {
    method: "GET",
    headers,
    cache: "no-store"
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch remediation history: ${response.status}`);
  }

  return (await response.json()) as RemediationHistoryItem[];
}

export async function approveRemediation(
  traceId: string,
  token?: string
): Promise<ApproveRemediationResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json"
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}/v1/remediation/approve`, {
    method: "POST",
    headers,
    body: JSON.stringify({ trace_id: traceId }),
    cache: "no-store"
  });

  if (!response.ok) {
    throw new Error(`Approval request failed: ${response.status}`);
  }

  return (await response.json()) as ApproveRemediationResponse;
}
