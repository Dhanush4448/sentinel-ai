from __future__ import annotations

import logging

from langchain.agents import create_agent

from agents.models.gemini import build_gemini_chat
from agents.tools.analyze_security_gaps import make_analyze_security_gaps_tool
from agents.tools.create_remediation_pr import make_create_remediation_pr_tool
from agents.tools.fetch_git_diff import make_fetch_git_diff_tool
from agents.tools.propose_security_fix import make_propose_security_fix_tool
from agents.tools.verify_fix import make_verify_fix_tool
from core.config.settings import Settings

logger = logging.getLogger(__name__)


def build_security_gap_agent_executor(*, settings: Settings):
    """
    Build an AgentExecutor that:
    1) Uses `fetch_git_diff` to obtain the unified PR diff.
    2) Uses `analyze_security_gaps` to analyze the diff for vulnerabilities/misconfigurations.

    The executor expects LangChain v1 agent state input with a `messages` list.
    """

    llm = build_gemini_chat(settings)

    tools = [
        make_fetch_git_diff_tool(settings=settings),
        make_analyze_security_gaps_tool(settings=settings),
        make_propose_security_fix_tool(settings=settings),
        make_verify_fix_tool(settings=settings),
        make_create_remediation_pr_tool(settings=settings),
    ]

    system_prompt = (
        "You are Sentinel-AI's autonomous remediation agent. "
        "You must use the available tools in sequence, preserve security constraints, "
        "and return structured JSON as requested."
    )
    executor = create_agent(
        model=llm,
        tools=tools,
        system_prompt=system_prompt,
    )

    logger.info("security_gap_agent_executor_ready")
    return executor

