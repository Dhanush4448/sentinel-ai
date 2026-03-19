from __future__ import annotations

import logging

from langchain.tools import tool

from core.config.settings import Settings
from core.github_client import fetch_pull_diff
from core.logging.context import get_correlation_id_scoped

logger = logging.getLogger(__name__)


def make_fetch_git_diff_tool(*, settings: Settings):
    """
    Create a tool that fetches a GitHub PR diff via GitHub API.
    """

    @tool(
        "fetch_git_diff",
        description=(
            "Fetch a unified diff for a GitHub Pull Request. "
            "Input must include `repo_full_name` (owner/repo) and `pull_number`."
        ),
    )
    async def _fetch_git_diff(repo_full_name: str, pull_number: int) -> str:
        logger.info("remediation_stage_fetch_diff_start", extra={"trace_id": get_correlation_id_scoped()})

        diff = await fetch_pull_diff(
            settings=settings,
            repo_full_name=repo_full_name,
            pull_number=pull_number,
        )

        # Keep the tool output bounded; the analysis tool can request narrower slices later if needed.
        max_chars = 250_000
        if len(diff.diff_text) > max_chars:
            result = diff.diff_text[:max_chars] + "\n\n...TRUNCATED..."
        else:
            result = diff.diff_text

        logger.info(
            "remediation_stage_fetch_diff_complete",
            extra={"trace_id": get_correlation_id_scoped(), "chars": len(result)},
        )
        return result

    return _fetch_git_diff

