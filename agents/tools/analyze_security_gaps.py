from __future__ import annotations

import json
import logging
from typing import Any

from langchain.tools import tool
from langchain_core.messages import HumanMessage, SystemMessage

from app.schemas.remediation import SecurityGapsReport
from agents.models.gemini import build_gemini_chat
from core.config.settings import Settings
from core.logging.context import get_correlation_id_scoped

logger = logging.getLogger(__name__)


def _extract_json_object(text: str) -> str:
    """
    Best-effort extraction of a single JSON object from model output.
    """

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return text
    return text[start : end + 1]


def make_analyze_security_gaps_tool(*, settings: Settings):
    """
    Create a tool that uses Gemini to analyze a diff for security gaps.
    """

    llm = build_gemini_chat(settings)

    system = (
        "You are a senior cloud security engineer performing security review of a GitHub PR diff. "
        "You must:\n"
        "- Identify security gaps (vulnerabilities, misconfigurations, insecure patterns).\n"
        "- Provide actionable remediation guidance.\n"
        "- Output ONLY valid JSON that matches the target schema keys exactly.\n\n"
        "Schema:\n"
        "{\n"
        '  "repo_full_name": string,\n'
        '  "pull_number": integer,\n'
        '  "summary": string,\n'
        '  "gaps": [\n'
        "    {\n"
        '      "title": string,\n'
        '      "severity": one of ["critical","high","medium","low","info"],\n'
        '      "description": string,\n'
        '      "evidence": string,\n'
        '      "recommendation": string,\n'
        '      "files": string[],\n'
        '      "cwe": string|null,\n'
        '      "confidence": number between 0 and 1\n'
        "    }\n"
        "  ]\n"
        "}\n"
    )

    @tool(
        "analyze_security_gaps",
        description=(
            "Analyze a GitHub PR unified diff for security gaps. "
            "Input fields: diff_text, repo_full_name, pull_number, max_gaps."
        ),
    )
    async def _analyze_security_gaps(
        diff_text: str,
        repo_full_name: str,
        pull_number: int,
        max_gaps: int = 20,
    ) -> str:
        logger.info(
            "remediation_stage_analyze_start",
            extra={"trace_id": get_correlation_id_scoped()},
        )
        # Keep the prompt bounded; huge diffs should be truncated by the agent/tool chain upstream.
        max_chars = 200_000
        if len(diff_text) > max_chars:
            diff_text = diff_text[:max_chars] + "\n\n...TRUNCATED..."

        user = (
            f"repo_full_name: {repo_full_name}\n"
            f"pull_number: {pull_number}\n"
            f"max_gaps: {max_gaps}\n\n"
            f"Unified diff:\n{diff_text}\n"
        )

        messages = [SystemMessage(content=system), HumanMessage(content=user)]
        resp = await llm.ainvoke(messages)
        content = getattr(resp, "content", None) or str(resp)

        candidate = _extract_json_object(content)
        try:
            report: SecurityGapsReport = SecurityGapsReport.model_validate_json(candidate)
            # Return JSON string to keep agent outputs predictable.
            logger.info(
                "remediation_stage_analyze_complete",
                extra={"trace_id": get_correlation_id_scoped(), "gap_count": len(report.gaps)},
            )
            return report.model_dump_json()
        except Exception as e:  # noqa: BLE001 - best-effort parsing
            logger.warning("Failed to parse structured security gaps JSON: %s", e)
            fallback: dict[str, Any] = {
                "repo_full_name": repo_full_name,
                "pull_number": pull_number,
                "summary": "Security analysis completed, but structured JSON parsing failed.",
                "gaps": [],
            }
            return json.dumps(fallback)

    return _analyze_security_gaps

