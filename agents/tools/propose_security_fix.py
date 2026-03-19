from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from langchain.tools import tool
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from agents.models.gemini import build_gemini_chat
from app.schemas.remediation import ProposedSecurityFix, SecurityGapsReport
from core.config.settings import Settings
from core.logging.context import get_correlation_id_scoped

logger = logging.getLogger(__name__)


def _extract_block(text: str, *, start_marker: str) -> str:
    idx = text.find(start_marker)
    if idx == -1:
        return ""
    return text[idx + len(start_marker) :].strip()


def _extract_section(text: str, *, section_header: str, next_header: str) -> str:
    start = text.find(section_header)
    if start == -1:
        return ""
    start = start + len(section_header)
    end = text.find(next_header, start)
    if end == -1:
        return text[start:].strip()
    return text[start:end].strip()


def _extract_unified_diff(text: str) -> str:
    # Prefer extracting from the first `diff --git` occurrence.
    m = re.search(r"diff --git .+?$", text, flags=re.MULTILINE)
    if not m:
        return ""
    idx = m.start()
    return text[idx:].strip()


def _load_chroma_vectorstore(*, settings: Settings):
    embeddings = GoogleGenerativeAIEmbeddings(
        google_api_key=settings.gemini_api_key,
        model="models/embedding-001",
    )

    try:
        # Newer versions
        from langchain_community.vectorstores import Chroma
    except Exception:  # noqa: BLE001 - compatibility shim
        from langchain_chroma import Chroma  # type: ignore

    return Chroma(
        persist_directory=settings.chroma_persist_dir,
        collection_name=settings.chroma_collection_name,
        embedding_function=embeddings,
    )


def make_propose_security_fix_tool(*, settings: Settings):
    """
    Create a tool that generates a surgical unified diff patch for the gaps.

    It uses ChromaDB as a local security standards RAG source.
    """

    llm = build_gemini_chat(settings)

    @tool(
        "propose_security_fix",
        description=(
            "Generate a surgical unified diff patch that fixes the provided SecurityGapsReport. "
            "Inputs: security_gaps_report_json, diff_text."
        ),
    )
    async def _propose_security_fix(
        security_gaps_report_json: str,
        diff_text: str,
    ) -> str:
        logger.info(
            "remediation_stage_propose_fix_start",
            extra={"trace_id": get_correlation_id_scoped()},
        )
        report = SecurityGapsReport.model_validate_json(security_gaps_report_json)

        max_diff_chars = 200_000
        if len(diff_text) > max_diff_chars:
            diff_text = diff_text[:max_diff_chars] + "\n\n...TRUNCATED..."

        # Build RAG context from ChromaDB.
        kb_context_parts: list[str] = []
        try:
            vectorstore = _load_chroma_vectorstore(settings=settings)
            for gap in report.gaps[:6]:
                query = f"{gap.title}\n{gap.description}\n{gap.recommendation}\n{gap.evidence}"
                docs = await asyncio.to_thread(vectorstore.similarity_search, query, k=3)
                for d in docs:
                    kb_context_parts.append(str(getattr(d, "page_content", d)))
                if len(kb_context_parts) >= 8:
                    break
        except Exception as e:  # noqa: BLE001 - RAG is best-effort
            logger.warning("chroma_retrieval_failed: %s", e)

        kb_context = "\n\n---\n\n".join(kb_context_parts).strip()
        if not kb_context:
            kb_context = "No local security standards were retrieved from ChromaDB."

        # Keep the model's output format strict so we can reliably extract the patch.
        system = (
            "You are a security-focused code remediation engine.\n\n"
            "You must generate a surgical patch as a unified diff that can be applied via `git apply`.\n"
            "The patch must address every gap in the report, without refactoring unrelated code.\n\n"
            "Security Standards (RAG from ChromaDB):\n"
            f"{kb_context}\n\n"
            "Important:\n"
            "- Follow the standards even if they require changing crypto/JWT details.\n"
            "- Examples: ensure JWT expiration/verification logic uses correct `exp` handling; "
            "ensure RSA signature uses correct padding (e.g., RSA-PSS) when the target codebase requires it.\n"
            "- Output MUST be formatted exactly as specified in the output template.\n"
        )

        # Diff text provides the context of what the PR is changing.
        user = (
            f"Target repo: {report.repo_full_name}\n"
            f"Pull number: {report.pull_number}\n\n"
            "SecurityGapsReport JSON:\n"
            f"{security_gaps_report_json}\n\n"
            "Unified diff currently being reviewed (from fetch_git_diff):\n"
            f"{diff_text}\n\n"
            "Now generate the remediation patch.\n"
        )

        output_template = (
            "Return exactly these headers in this order:\n"
            "COMMIT_MESSAGE:\n"
            "one line commit message\n\n"
            "PR_TITLE:\n"
            "one line PR title\n\n"
            "SECURITY_IMPACT_SUMMARY_MD:\n"
            "markdown summary (can be multiple lines)\n\n"
            "PATCH_DIFF:\n"
            "unified diff patch ONLY, starting with a line `diff --git ...` and continuing until EOF\n"
        )

        from langchain_core.messages import HumanMessage, SystemMessage

        messages = [
            SystemMessage(content=system),
            HumanMessage(content=user + "\n" + output_template),
        ]
        resp = await llm.ainvoke(messages)
        content = getattr(resp, "content", None) or str(resp)

        commit_message = _extract_section(
            content,
            section_header="COMMIT_MESSAGE:",
            next_header="PR_TITLE:",
        )
        pr_title = _extract_section(
            content,
            section_header="PR_TITLE:",
            next_header="SECURITY_IMPACT_SUMMARY_MD:",
        )
        summary_section = _extract_section(
            content,
            section_header="SECURITY_IMPACT_SUMMARY_MD:",
            next_header="PATCH_DIFF:",
        )
        patch = _extract_unified_diff(_extract_block(content, start_marker="PATCH_DIFF:"))

        # Fallbacks if the model deviates slightly.
        if not commit_message:
            commit_message = f"chore(sentinel): remediate security gaps for PR {report.pull_number}"
        if not pr_title:
            pr_title = f"Security remediation for PR {report.pull_number}"
        if not summary_section:
            summary_section = "Security remediation proposed and validated (see patch for details)."
        if not patch:
            # As a last resort, return an empty patch so verify_fix can fail safely.
            patch = ""

        proposed = ProposedSecurityFix(
            repo_full_name=report.repo_full_name,
            pull_number=report.pull_number,
            patch_unified_diff=patch,
            commit_message=commit_message.strip(),
            pr_title=pr_title.strip(),
            security_impact_summary_md=summary_section.strip(),
            files_changed=[],
        )

        # Best-effort: extract file paths from diff headers.
        if patch:
            changed_files: list[str] = []
            for line in patch.splitlines():
                if line.startswith("diff --git "):
                    # Typical: diff --git a/path b/path
                    parts = line.split()
                    if len(parts) >= 4:
                        a_path = parts[2].removeprefix("a/")
                        b_path = parts[3].removeprefix("b/")
                        if a_path not in changed_files:
                            changed_files.append(a_path)
                        if b_path not in changed_files:
                            changed_files.append(b_path)
            proposed.files_changed = changed_files

        logger.info(
            "remediation_stage_propose_fix_complete",
            extra={"trace_id": get_correlation_id_scoped(), "patch_len": len(proposed.patch_unified_diff)},
        )
        return proposed.model_dump_json()

    return _propose_security_fix

