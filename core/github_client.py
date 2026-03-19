from __future__ import annotations

import asyncio
from dataclasses import dataclass
import os
import re
import subprocess
import tempfile
import uuid

import httpx

from core.config.settings import Settings


@dataclass(frozen=True)
class PullDiff:
    repo_full_name: str
    pull_number: int
    diff_text: str


def parse_repo_full_name(repo_full_name: str) -> tuple[str, str]:
    """
    Convert `owner/repo` into (`owner`, `repo`).
    """

    parts = repo_full_name.strip().split("/")
    if len(parts) != 2:
        raise ValueError("repo_full_name must be in the form 'owner/repo'")
    return parts[0], parts[1]


async def fetch_pull_diff(*, settings: Settings, repo_full_name: str, pull_number: int) -> PullDiff:
    """
    Fetch a unified diff for a GitHub Pull Request.

    Uses the PR metadata endpoint to discover `diff_url`.
    """

    if not settings.github_token:
        raise ValueError("Missing GITHUB_TOKEN in environment.")

    owner, repo = parse_repo_full_name(repo_full_name)

    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    async with httpx.AsyncClient(base_url=settings.github_api_base, timeout=30) as client:
        pr_resp = await client.get(f"/repos/{owner}/{repo}/pulls/{pull_number}", headers=headers)
        pr_resp.raise_for_status()
        pr_data = pr_resp.json()

        diff_url = pr_data.get("diff_url")
        if not diff_url:
            raise RuntimeError("GitHub PR response did not include 'diff_url'.")

        diff_headers = {
            "Authorization": headers["Authorization"],
            "Accept": "application/vnd.github.v3.diff",
        }

        diff_resp = await client.get(diff_url, headers=diff_headers)
        diff_resp.raise_for_status()
        diff_text = diff_resp.text

    return PullDiff(repo_full_name=repo_full_name, pull_number=pull_number, diff_text=diff_text)


def _extract_unified_diff(patch_unified_diff: str) -> str:
    # Remove any surrounding code fences and keep the `diff --git ...` section.
    fence_match = re.search(r"```(?:diff)?\s*\n(?P<diff>.*)```", patch_unified_diff, flags=re.DOTALL)
    if fence_match:
        candidate = fence_match.group("diff").strip()
    else:
        candidate = patch_unified_diff.strip()

    # Ensure `git apply` can parse: start at first `diff --git`.
    m = re.search(r"diff --git .+?$", candidate, flags=re.MULTILINE)
    if m:
        return candidate[m.start() :].strip()
    return candidate


def _run_cmd(cmd: list[str], *, cwd: str, timeout_s: int = 120) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def _create_remediation_pr_sync(
    *,
    settings: Settings,
    repo_full_name: str,
    pull_number: int,
    patch_unified_diff: str,
    commit_message: str,
    pr_title: str,
    security_impact_summary_md: str,
    default_branch: str,
) -> dict[str, object]:
    if not settings.github_token:
        raise ValueError("Missing GITHUB_TOKEN in environment.")

    owner, repo = parse_repo_full_name(repo_full_name)
    remote_url = f"https://x-access-token:{settings.github_token}@github.com/{owner}/{repo}.git"

    branch_name = f"sentinel-fix/{uuid.uuid4().hex}"
    patch = _extract_unified_diff(patch_unified_diff)

    with tempfile.TemporaryDirectory(prefix="sentinel-pr-") as tmpdir:
        repo_dir = os.path.join(tmpdir, "repo")

        # Clone base branch.
        subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", "--branch", default_branch, remote_url, repo_dir],
            check=True,
            capture_output=True,
            text=True,
        )

        # Fetch PR head so patch context matches the PR's changes.
        subprocess.run(
            [
                "git",
                "fetch",
                "--quiet",
                "--depth",
                "1",
                "origin",
                f"refs/pull/{pull_number}/head:sentinel-pr-head",
            ],
            check=True,
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )

        subprocess.run(
            ["git", "checkout", "--quiet", "-b", branch_name, "sentinel-pr-head"],
            check=True,
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )

        # Write patch to file so we can both check/apply.
        patch_path = os.path.join(repo_dir, "sentinel_patch.diff")
        with open(patch_path, "w", encoding="utf-8") as f:
            f.write(patch)

        rc, _, stderr = _run_cmd(["git", "apply", "--check", patch_path], cwd=repo_dir, timeout_s=120)
        if rc != 0:
            raise RuntimeError(f"Patch failed to apply cleanly: {stderr[:1200]}")

        rc, _, stderr = _run_cmd(["git", "apply", patch_path], cwd=repo_dir, timeout_s=120)
        if rc != 0:
            raise RuntimeError(f"Patch application failed: {stderr[:1200]}")

        # Ensure we actually changed something.
        rc, stdout, _ = _run_cmd(["git", "status", "--porcelain"], cwd=repo_dir, timeout_s=30)
        if not stdout.strip():
            return {
                "status": "NOT_CREATED",
                "branch_name": branch_name,
                "pr_number": None,
                "pr_url": None,
                "details": "Patch applied cleanly but produced no changes.",
            }

        subprocess.run(["git", "add", "-A"], check=True, cwd=repo_dir, capture_output=True, text=True)
        subprocess.run(
            ["git", "commit", "-m", commit_message],
            check=True,
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )

        subprocess.run(
            ["git", "push", "--quiet", "origin", branch_name],
            check=True,
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )

    # PR creation is done outside of the sync git block.
    return {
        "status": "PUSHED",
        "branch_name": branch_name,
    }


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
    """
    Create a remediation PR:
    - clone repo
    - branch from PR head
    - apply patch + commit
    - push branch
    - open a PR with markdown 'Security Impact Summary'
    """

    if not settings.github_token:
        raise ValueError("Missing GITHUB_TOKEN in environment.")

    owner, repo = parse_repo_full_name(repo_full_name)

    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    async with httpx.AsyncClient(base_url=settings.github_api_base, timeout=30) as client:
        repo_resp = await client.get(f"/repos/{owner}/{repo}", headers=headers)
        repo_resp.raise_for_status()
        default_branch = repo_resp.json().get("default_branch") or "main"

        pushed = await asyncio.to_thread(
            _create_remediation_pr_sync,
            settings=settings,
            repo_full_name=repo_full_name,
            pull_number=pull_number,
            patch_unified_diff=patch_unified_diff,
            commit_message=commit_message,
            pr_title=pr_title,
            security_impact_summary_md=security_impact_summary_md,
            default_branch=default_branch,
        )

        if pushed.get("status") != "PUSHED":
            return {
                "repo_full_name": repo_full_name,
                "pull_number": pull_number,
                "status": "NOT_CREATED",
                "branch_name": pushed.get("branch_name"),
                "pr_number": None,
                "pr_url": None,
                "details": pushed.get("details") or "Patch resulted in no PR.",
            }

        branch_name = str(pushed["branch_name"])
        # PR body must include Security Impact Summary.
        pr_body = f"## Security Impact Summary\n\n{security_impact_summary_md}\n"

        pr_payload = {
            "title": pr_title,
            "head": f"{owner}:{branch_name}",
            "base": default_branch,
            "body": pr_body,
        }
        pr_resp = await client.post(f"/repos/{owner}/{repo}/pulls", headers=headers, json=pr_payload)
        pr_resp.raise_for_status()
        pr_data = pr_resp.json()

    return {
        "repo_full_name": repo_full_name,
        "pull_number": pull_number,
        "status": "CREATED",
        "branch_name": branch_name,
        "pr_number": pr_data.get("number"),
        "pr_url": pr_data.get("html_url"),
        "details": "Remediation PR created successfully.",
    }


async def merge_pull_request(
    *,
    settings: Settings,
    repo_full_name: str,
    pull_number: int,
    commit_title: str | None = None,
) -> dict[str, object]:
    """
    Merge a GitHub Pull Request via GitHub API.
    """

    if not settings.github_token:
        raise ValueError("Missing GITHUB_TOKEN in environment.")

    owner, repo = parse_repo_full_name(repo_full_name)
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    payload: dict[str, object] = {
        "merge_method": "squash",
    }
    if commit_title:
        payload["commit_title"] = commit_title

    async with httpx.AsyncClient(base_url=settings.github_api_base, timeout=30) as client:
        resp = await client.put(
            f"/repos/{owner}/{repo}/pulls/{pull_number}/merge",
            headers=headers,
            json=payload,
        )
        if resp.status_code not in (200, 201):
            detail = ""
            try:
                detail = resp.json().get("message", "")
            except Exception:  # noqa: BLE001
                detail = resp.text
            raise RuntimeError(f"GitHub merge failed ({resp.status_code}): {detail[:500]}")
        data = resp.json()

    return {
        "merged": bool(data.get("merged", False)),
        "message": data.get("message"),
        "sha": data.get("sha"),
    }

