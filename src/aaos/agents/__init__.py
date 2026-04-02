# src/aaos/agents/__init__.py
from .base import Agent, AgentRole, AgentState
from .prompts import get_prompt, EXECUTION_AGENT_PROMPT, VERIFICATION_AGENT_PROMPT, ARBITRATION_AGENT_PROMPT
from .concrete import BuilderAgent, AuditorAgent, JudgeAgent, create_agent_pool

__all__ = [
    "Agent",
    "AgentRole",
    "AgentState",
    "get_prompt",
    "EXECUTION_AGENT_PROMPT",
    "VERIFICATION_AGENT_PROMPT",
    "ARBITRATION_AGENT_PROMPT",
    "BuilderAgent",
    "AuditorAgent",
    "JudgeAgent",
    "create_agent_pool",
]