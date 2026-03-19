from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SecurityGap(BaseModel):
    title: str = Field(..., description="Short title of the gap.")
    severity: Literal["critical", "high", "medium", "low", "info"] = Field(
        ..., description="Severity level."
    )
    description: str = Field(..., description="What is wrong and why it matters.")
    evidence: str = Field(..., description="Relevant snippet / diff evidence.")
    recommendation: str = Field(..., description="How to fix the issue.")
    files: list[str] = Field(default_factory=list, description="Files implicated in the issue.")
    cwe: str | None = Field(default=None, description="Optional CWE identifier.")
    confidence: float = Field(default=0.5, ge=0.0, le=1.0, description="Assessment confidence.")


class SecurityGapsReport(BaseModel):
    repo_full_name: str
    pull_number: int
    summary: str
    gaps: list[SecurityGap] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProposedSecurityFix(BaseModel):
    """
    Output of `propose_security_fix`: a surgical unified diff plus PR metadata.
    """

    repo_full_name: str
    pull_number: int
    patch_unified_diff: str
    commit_message: str
    pr_title: str
    security_impact_summary_md: str
    files_changed: list[str] = Field(default_factory=list)


class FixVerificationResult(BaseModel):
    """
    Output of `verify_fix`.
    """

    repo_full_name: str
    pull_number: int
    status: Literal["SUCCESS", "FAILURE"]
    details: str
    test_report_md: str | None = None


class RemediationPullRequestResult(BaseModel):
    """
    Output of `create_remediation_pr`.
    """

    repo_full_name: str
    pull_number: int
    status: Literal["CREATED", "NOT_CREATED", "FAILED"]
    branch_name: str | None = None
    pr_number: int | None = None
    pr_url: str | None = None
    details: str | None = None


class RemediationResult(BaseModel):
    """
    UI/Frontend-friendly result of a full remediation attempt.
    """

    trace_id: str
    pr_url: str | None = None
    pr_number: int | None = None
    patch_unified_diff: str | None = None
    status: Literal["ANALYZED", "VERIFIED", "PR_CREATED", "MERGED", "FAILED"]
    # Thought process items should be short, actionable, and UI-safe (no secrets).
    thought_trace: list[str] = Field(default_factory=list)
    # Optional additional detail for debugging/failure triage.
    details: str | None = None


class RemediationHistoryItem(BaseModel):
    trace_id: str
    status: Literal["ANALYZED", "VERIFIED", "PR_CREATED", "MERGED", "FAILED"]
    pr_url: str | None = None
    pr_number: int | None = None
    repo_full_name: str | None = None
    pull_number: int | None = None
    patch_unified_diff: str | None = None
    thought_trace: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ApproveRemediationRequest(BaseModel):
    trace_id: str
    pr_number: int | None = None
    pr_url: str | None = None


class ApproveRemediationResponse(BaseModel):
    trace_id: str
    status: Literal["APPROVED", "REJECTED", "PENDING"]
    message: str

