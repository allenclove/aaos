# src/aaos/services/agent_pool.py
from typing import Dict, Optional
import structlog

from aaos.agents.base import Agent, AgentRole, AgentState


logger = structlog.get_logger()


class AgentPool:
    """固定大小的Agent池，适合树莓派"""

    def __init__(self):
        self._agents: Dict[str, Agent] = {}
        self._by_role: Dict[AgentRole, str] = {}

    def add_agent(self, agent: Agent) -> None:
        self._agents[agent.id] = agent
        self._by_role[agent.role] = agent.id
        logger.info("agent_added", agent_id=agent.id, role=agent.role)

    def get(self, agent_id: str) -> Optional[Agent]:
        return self._agents.get(agent_id)

    def get_by_role(self, role: AgentRole) -> Optional[Agent]:
        agent_id = self._by_role.get(role)
        return self._agents.get(agent_id) if agent_id else None

    def acquire(self, role: AgentRole) -> Optional[Agent]:
        agent = self.get_by_role(role)
        if agent and agent.state == AgentState.IDLE:
            return agent
        return None

    def release(self, agent: Agent) -> None:
        agent.complete_task()
        logger.info("agent_released", agent_id=agent.id)

    def get_all_status(self) -> list:
        return [a.get_status() for a in self._agents.values()]

    async def health_check(self) -> dict:
        return {
            "total": len(self._agents),
            "idle": sum(
                1 for a in self._agents.values() if a.state == AgentState.IDLE
            ),
            "busy": sum(
                1 for a in self._agents.values() if a.state == AgentState.BUSY
            ),
            "error": sum(
                1 for a in self._agents.values() if a.state == AgentState.ERROR
            ),
        }