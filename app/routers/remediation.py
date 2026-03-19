from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request

from app.deps import get_current_subject, get_settings
from app.github_client import merge_pull_request
from app.schemas.remediation import (
    ApproveRemediationRequest,
    ApproveRemediationResponse,
    RemediationHistoryItem,
    RemediationResult,
)
from app.services.history_service import get_history_repository
from app.services.security_remediation_service import analyze_pull_request_security_gaps
from agents.tools.contracts import GitDiffAnalysisInput

router = APIRouter(prefix="/v1/remediation", tags=["remediation"])
logger = logging.getLogger(__name__)


@router.post(
    "/security-gaps",
    summary="Analyze a GitHub PR diff for security gaps",
    response_model=RemediationResult,
)
async def security_gaps(
    payload: GitDiffAnalysisInput,
    request: Request,
    _subject: str = Depends(get_current_subject),
) -> RemediationResult:
    trace_id = getattr(request.state, "correlation_id", None) or "unknown-trace-id"
    return await analyze_pull_request_security_gaps(payload=payload, trace_id=trace_id)


@router.get(
    "/remediations",
    summary="Remediation history",
    response_model=list[RemediationHistoryItem],
)
async def remediations_history() -> list[RemediationHistoryItem]:
    repo = get_history_repository()
    return await repo.get_all()


@router.post(
    "/approve",
    summary="Approve and merge a remediation PR",
    response_model=ApproveRemediationResponse,
)
async def approve_remediation(
    payload: ApproveRemediationRequest,
    _subject: str = Depends(get_current_subject),
) -> ApproveRemediationResponse:
    repo = get_history_repository()
    settings = get_settings()
    item = await repo.get_by_trace_id(payload.trace_id)
    if not item:
        return ApproveRemediationResponse(
            trace_id=payload.trace_id,
            status="REJECTED",
            message="No remediation found for the provided trace_id.",
        )

    if not item.pr_number:
        return ApproveRemediationResponse(
            trace_id=payload.trace_id,
            status="REJECTED",
            message="Remediation does not have an associated PR number to merge.",
        )

    if not item.repo_full_name:
        return ApproveRemediationResponse(
            trace_id=payload.trace_id,
            status="REJECTED",
            message="Remediation is missing repo metadata; cannot merge PR.",
        )

    try:
        merge_result = await merge_pull_request(
            settings=settings,
            repo_full_name=item.repo_full_name,
            pull_number=item.pr_number,
            commit_title=f"Sentinel-AI merge for trace {payload.trace_id}",
        )
        if not merge_result.get("merged"):
            return ApproveRemediationResponse(
                trace_id=payload.trace_id,
                status="REJECTED",
                message=f"GitHub merge failed: {merge_result.get('message', 'unknown reason')}",
            )
    except Exception as e:  # noqa: BLE001
        logger.exception("remediation_approve_failed", extra={"trace_id": payload.trace_id})
        return ApproveRemediationResponse(
            trace_id=payload.trace_id,
            status="REJECTED",
            message=f"Merge operation failed: {str(e)[:300]}",
        )

    await repo.update_status(
        trace_id=payload.trace_id,
        status="MERGED",
        thought_message=f"PR_MERGE: merged #{item.pr_number}",
    )
    return ApproveRemediationResponse(
        trace_id=payload.trace_id,
        status="APPROVED",
        message=f"Pull Request #{item.pr_number} merged successfully.",
    )

