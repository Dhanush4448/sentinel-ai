from __future__ import annotations

import asyncio
import logging
import os
import re
import subprocess
import tempfile
from typing import Any

from langchain.tools import tool

from app.schemas.remediation import FixVerificationResult, ProposedSecurityFix
from core.config.settings import Settings
from core.logging.context import get_correlation_id_scoped

logger = logging.getLogger(__name__)


def _run_cmd(cmd: list[str], *, cwd: str, timeout_s: int) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )
    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    return proc.returncode, stdout, stderr


def _extract_diff_for_git_apply(patch_unified_diff: str) -> str:
    # Ensure we start at `diff --git ...` so `git apply` can parse it.
    m = re.search(r"diff --git .+?$", patch_unified_diff, flags=re.MULTILINE)
    if not m:
        return patch_unified_diff.strip()
    return patch_unified_diff[m.start() :].strip()


def _verify_fix_sync(
    *,
    settings: Settings,
    repo_full_name: str,
    pull_number: int,
    patch_unified_diff: str,
    default_branch: str,
    timeout_s: int,
) -> dict[str, Any]:
    if not settings.github_token:
        raise ValueError("Missing GITHUB_TOKEN in environment.")

    owner, repo = repo_full_name.split("/", 1)
    remote_url = f"https://x-access-token:{settings.github_token}@github.com/{owner}/{repo}.git"

    patch = _extract_diff_for_git_apply(patch_unified_diff)

    with tempfile.TemporaryDirectory(prefix="sentinel-verify-") as tmpdir:
        repo_dir = os.path.join(tmpdir, "repo")

        # Clone base branch shallowly for speed, then fetch PR head.
        subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", "--branch", default_branch, remote_url, repo_dir],
            check=True,
            capture_output=True,
            text=True,
        )

        subprocess.run(
            ["git", "fetch", "--quiet", "--depth", "1", "origin", f"refs/pull/{pull_number}/head:sentinel-pr-head"],
            check=True,
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )

        subprocess.run(
            ["git", "checkout", "--quiet", "sentinel-pr-head"],
            check=True,
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )

        # Validate patch applies (best-effort via `git apply --check` on temp file).
        patch_path = os.path.join(repo_dir, "sentinel_patch.diff")
        with open(patch_path, "w", encoding="utf-8") as f:
            f.write(patch)

        rc, stdout, stderr = _run_cmd(
            ["git", "apply", "--check", patch_path],
            cwd=repo_dir,
            timeout_s=timeout_s,
        )
        if rc != 0:
            return {
                "status": "FAILURE",
                "details": "Patch did not apply cleanly (git apply --check failed).",
                "test_report_md": f"```text\n{stderr[:8000]}\n```",
            }

        # Apply patch.
        rc, stdout, stderr = _run_cmd(
            ["git", "apply", patch_path],
            cwd=repo_dir,
            timeout_s=timeout_s,
        )
        if rc != 0:
            return {
                "status": "FAILURE",
                "details": "Patch application failed (git apply failed).",
                "test_report_md": f"```text\n{stderr[:8000]}\n```",
            }

        # Run lightweight "CI simulator": compile + unittest discovery if tests exist.
        compile_rc, compile_out, compile_err = _run_cmd(
            ["python", "-m", "compileall", "-q", "."],
            cwd=repo_dir,
            timeout_s=timeout_s,
        )
        if compile_rc != 0:
            return {
                "status": "FAILURE",
                "details": "Syntax/compile step failed after applying patch.",
                "test_report_md": f"```text\n{(compile_err or compile_out)[:8000]}\n```",
            }

        tests_dir = os.path.join(repo_dir, "tests")
        if os.path.isdir(tests_dir):
            unittest_cmd = ["python", "-m", "unittest", "discover", "-s", "tests", "-p", "test*.py"]
            unit_rc, unit_out, unit_err = _run_cmd(
                unittest_cmd,
                cwd=repo_dir,
                timeout_s=timeout_s,
            )
            if unit_rc != 0:
                return {
                    "status": "FAILURE",
                    "details": "Unit test discovery/execution failed.",
                    "test_report_md": f"```text\n{(unit_err or unit_out)[:8000]}\n```",
                }

        return {
            "status": "SUCCESS",
            "details": "Mock CI simulator passed (patch applied + compile/tests OK).",
            "test_report_md": "Mock CI simulator passed successfully.",
        }


def make_verify_fix_tool(*, settings: Settings):
    """
    Validation Simulator tool.

    Simulates CI by applying the proposed patch on top of the PR head and running
    lightweight checks (compile + unittest discovery when present).
    """

    @tool(
        "verify_fix",
        description=(
            "Validation Simulator: apply proposed_security_fix patch to the PR head and run a mock CI suite. "
            "Input: proposed_fix_json."
        ),
    )
    async def _verify_fix(proposed_fix_json: str) -> str:
        proposed = ProposedSecurityFix.model_validate_json(proposed_fix_json)
        logger.info(
            "remediation_stage_verify_start",
            extra={"trace_id": get_correlation_id_scoped()},
        )

        # Determine default branch via a cheap API call (needed for clone).
        if not settings.github_token:
            raise ValueError("Missing GITHUB_TOKEN in environment.")

        import httpx

        owner, repo = proposed.repo_full_name.split("/", 1)
        headers = {
            "Authorization": f"Bearer {settings.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        async with httpx.AsyncClient(base_url=settings.github_api_base, timeout=30) as client:
            repo_resp = await client.get(f"/repos/{owner}/{repo}", headers=headers)
            repo_resp.raise_for_status()
            default_branch = repo_resp.json().get("default_branch") or "main"

        logger.info(
            "remediation_stage_verify_complete",
            extra={"trace_id": get_correlation_id_scoped(), "default_branch": default_branch},
        )

        result = await asyncio.to_thread(
            _verify_fix_sync,
            settings=settings,
            repo_full_name=proposed.repo_full_name,
            pull_number=proposed.pull_number,
            patch_unified_diff=proposed.patch_unified_diff,
            default_branch=default_branch,
            timeout_s=120,
        )

        verification = FixVerificationResult(
            repo_full_name=proposed.repo_full_name,
            pull_number=proposed.pull_number,
            status=result["status"],  # type: ignore[typeddict-item]
            details=result.get("details", ""),
            test_report_md=result.get("test_report_md"),
        )
        logger.info(
            "remediation_stage_verify_result",
            extra={"trace_id": get_correlation_id_scoped(), "status": verification.status},
        )
        return verification.model_dump_json()

    return _verify_fix

