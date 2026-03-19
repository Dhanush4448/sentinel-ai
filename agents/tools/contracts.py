from __future__ import annotations

from pydantic import BaseModel, Field


class GitDiffAnalysisInput(BaseModel):
    """
    Input contract for analyzing GitHub PR diffs.
    """

    repo_full_name: str = Field(..., description="GitHub repo in the form 'owner/repo'.")
    pull_number: int = Field(..., ge=1, description="GitHub Pull Request number.")
    max_gaps: int = Field(default=20, ge=1, le=200, description="Maximum number of gaps to report.")


# Backwards-compatible alias used by router/service modules.
GitDiffAnalysisInput = GitDiffAnalysisInput

