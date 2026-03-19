from __future__ import annotations

# Compatibility wrapper for the GitHub client layer.
#
# The autonomous-remediation tools are documented under `app/github_client.py`,
# while the core implementations live in `core/github_client.py`.

from core.github_client import create_remediation_pr as _create_remediation_pr
from core.github_client import fetch_pull_diff as fetch_pull_diff
from core.github_client import merge_pull_request as _merge_pull_request
from core.github_client import parse_repo_full_name as parse_repo_full_name

from core.config.settings import Settings


async def create_remediation_pr(
    *,
    settings: Settings,
    repo_full_name: str,
    pull_number: int,
    patch_unified_diff: str,
    commit_message: str,
    pr_title: str,
    security_impact_summary_md: str,
) -> dict[str, object]:
    return await _create_remediation_pr(
        settings=settings,
        repo_full_name=repo_full_name,
        pull_number=pull_number,
        patch_unified_diff=patch_unified_diff,
        commit_message=commit_message,
        pr_title=pr_title,
        security_impact_summary_md=security_impact_summary_md,
    )


async def merge_pull_request(
    *,
    settings: Settings,
    repo_full_name: str,
    pull_number: int,
    commit_title: str | None = None,
) -> dict[str, object]:
    return await _merge_pull_request(
        settings=settings,
        repo_full_name=repo_full_name,
        pull_number=pull_number,
        commit_title=commit_title,
    )

