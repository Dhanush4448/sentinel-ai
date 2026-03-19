from __future__ import annotations

import logging

from langchain.tools import tool

from app.github_client import create_remediation_pr
from app.schemas.remediation import FixVerificationResult, ProposedSecurityFix, RemediationPullRequestResult
from core.config.settings import Settings
from core.logging.context import get_correlation_id_scoped

logger = logging.getLogger(__name__)


def make_create_remediation_pr_tool(*, settings: Settings):
    """
    Create a GitHub PR with the proposed patch.
    """

    @tool(
        "create_remediation_pr",
        description=(
            "Create a remediation GitHub Pull Request by committing a proposed_security_fix patch. "
            "Inputs: proposed_fix_json, verification_result_json."
        ),
    )
    async def _create_remediation_pr(
        proposed_fix_json: str,
        verification_result_json: str,
    ) -> str:
        logger.info(
            "remediation_stage_pr_start",
            extra={"trace_id": get_correlation_id_scoped()},
        )
        proposed = ProposedSecurityFix.model_validate_json(proposed_fix_json)
        verification = FixVerificationResult.model_validate_json(verification_result_json)

        if verification.status != "SUCCESS":
            logger.info(
                "remediation_stage_pr_skipped",
                extra={"trace_id": get_correlation_id_scoped(), "reason": verification.details},
            )
            result = RemediationPullRequestResult(
                repo_full_name=proposed.repo_full_name,
                pull_number=proposed.pull_number,
                status="NOT_CREATED",
                details="Verification simulator did not return SUCCESS; PR not created.",
            )
            return result.model_dump_json()

        logger.info("creating_remediation_pr", extra={"branch_hint": "sentinel-fix"})

        pr_result = await create_remediation_pr(
            settings=settings,
            repo_full_name=proposed.repo_full_name,
            pull_number=proposed.pull_number,
            patch_unified_diff=proposed.patch_unified_diff,
            commit_message=proposed.commit_message,
            pr_title=proposed.pr_title,
            security_impact_summary_md=proposed.security_impact_summary_md,
        )

        result = RemediationPullRequestResult.model_validate(pr_result)
        logger.info(
            "remediation_stage_pr_complete",
            extra={
                "trace_id": get_correlation_id_scoped(),
                "status": result.status,
                "pr_number": result.pr_number,
            },
        )
        return result.model_dump_json()

    return _create_remediation_pr

