from __future__ import annotations

import json
import logging

from app.deps import get_settings
from app.schemas.remediation import RemediationHistoryItem, RemediationResult, SecurityGapsReport
from app.services.history_service import get_history_repository
from agents.agent_executor import build_security_gap_agent_executor
from agents.tools.contracts import GitDiffAnalysisInput
from core.logging.context import get_correlation_id_scoped

logger = logging.getLogger(__name__)


def _extract_json_object(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return text
    return text[start : end + 1]


def _extract_agent_output(result: object) -> object | None:
    """
    Normalize outputs from both legacy AgentExecutor and LangChain v1 `create_agent`.
    """
    if not isinstance(result, dict):
        return None

    # Legacy path.
    if "output" in result:
        return result.get("output")

    # LangChain v1 path.
    if "structured_response" in result:
        return result.get("structured_response")

    messages = result.get("messages")
    if isinstance(messages, list) and messages:
        last = messages[-1]
        content = getattr(last, "content", None)
        if content is not None:
            return content
    return None


async def _save_history(result: RemediationResult, *, payload: GitDiffAnalysisInput) -> None:
    repo = get_history_repository()
    await repo.save(
        RemediationHistoryItem(
            trace_id=result.trace_id,
            status=result.status,
            pr_url=result.pr_url,
            pr_number=result.pr_number,
            repo_full_name=payload.repo_full_name,
            pull_number=payload.pull_number,
            patch_unified_diff=result.patch_unified_diff,
            thought_trace=result.thought_trace,
        )
    )


async def analyze_pull_request_security_gaps(
    *,
    payload: GitDiffAnalysisInput,
    trace_id: str | None = None,
) -> RemediationResult:
    """
    Orchestrate end-to-end autonomous remediation via LangChain AgentExecutor.
    """

    settings = get_settings()
    executor = build_security_gap_agent_executor(settings=settings)

    resolved_trace_id = trace_id or get_correlation_id_scoped() or ""
    if not resolved_trace_id:
        # Always return something deterministic for UI; logging will still include correlation_id.
        resolved_trace_id = "unknown-trace-id"
    logger.info("remediation_orchestration_start", extra={"trace_id": resolved_trace_id})

    # We embed workflow instructions in user content for deterministic tool ordering.
    user_prompt = (
        "Autonomous remediation task (must follow this exact tool sequence):\n"
        "1) Call `fetch_git_diff` with `repo_full_name` and `pull_number`.\n"
        "2) Call `analyze_security_gaps` with: diff_text, repo_full_name, pull_number, max_gaps.\n"
        "3) Call `propose_security_fix` with: security_gaps_report_json (from step 2) and diff_text.\n"
        "4) Call `verify_fix` with: proposed_fix_json (from step 3).\n"
        "5) Only if verify_fix.status == 'SUCCESS', call `create_remediation_pr` with: "
        "proposed_fix_json (from step 3) and verification_result_json (from step 4).\n\n"
        "Final output requirements:\n"
        "- Return ONLY valid `RemediationResult` JSON with keys: trace_id, pr_url, pr_number, patch_unified_diff, status, thought_trace.\n"
        "- Populate `thought_trace` with short UI-safe step entries.\n"
        "- Populate `trace_id` from the provided trace_id field.\n\n"
        f"trace_id: {resolved_trace_id}\n"
        f"Input:\n{payload.model_dump_json()}"
    )

    result = await executor.ainvoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": user_prompt,
                }
            ],
        }
    )

    agent_output = _extract_agent_output(result)
    if not agent_output:
        raise RuntimeError("Agent did not produce an output.")

    # Parse the agent's final JSON output into `RemediationResult`.
    if isinstance(agent_output, dict):
        agent_output.setdefault("trace_id", resolved_trace_id)
        parsed = RemediationResult.model_validate(agent_output)
        logger.info(
            "remediation_orchestration_complete",
            extra={"trace_id": resolved_trace_id, "status": parsed.status},
        )
        await _save_history(parsed, payload=payload)
        return parsed

    try:
        parsed = RemediationResult.model_validate_json(agent_output)
        logger.info(
            "remediation_orchestration_complete",
            extra={"trace_id": resolved_trace_id, "status": parsed.status},
        )
        await _save_history(parsed, payload=payload)
        return parsed
    except Exception as e:
        # Best-effort: extract the first JSON object to be resilient to formatting noise.
        candidate = _extract_json_object(str(agent_output))
        try:
            candidate_obj = json.loads(candidate)
            if isinstance(candidate_obj, dict):
                candidate_obj.setdefault("trace_id", resolved_trace_id)
            parsed = RemediationResult.model_validate(candidate_obj)
            logger.info(
                "remediation_orchestration_complete",
                extra={"trace_id": resolved_trace_id, "status": parsed.status},
            )
            await _save_history(parsed, payload=payload)
            return parsed
        except Exception:
            # Backward-compat fallback: if the agent still returns SecurityGapsReport,
            # map it to the new RemediationResult contract.
            try:
                gaps = SecurityGapsReport.model_validate_json(candidate)
                parsed = RemediationResult(
                    trace_id=resolved_trace_id,
                    pr_url=None,
                    pr_number=None,
                    status="ANALYZED",
                    thought_trace=[
                        "FETCH_DIFF: completed",
                        f"ANALYZE: found {len(gaps.gaps)} gaps",
                        "AUTONOMOUS_REMEDIATION: not fully completed",
                    ],
                    details=gaps.summary,
                )
                logger.info(
                    "remediation_orchestration_complete",
                    extra={"trace_id": resolved_trace_id, "status": parsed.status},
                )
                await _save_history(parsed, payload=payload)
                return parsed
            except Exception:
                pass
            parsed = RemediationResult(
                trace_id=resolved_trace_id,
                pr_url=None,
                pr_number=None,
                status="FAILED",
                thought_trace=[
                    "AGENT_OUTPUT_PARSE: failed",
                    f"reason: {str(e)[:300]}",
                ],
                details="Agent output could not be parsed into RemediationResult.",
            )
            await _save_history(parsed, payload=payload)
            return parsed

