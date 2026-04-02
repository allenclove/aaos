# tests/unit/agents/test_base.py
import pytest
from aaos.agents.base import Agent, AgentRole, AgentState


# 创建一个具体的测试Agent类
class MockTestAgent(Agent):
    async def execute(self, message):
        return {"status": "done"}


def test_agent_creation():
    agent = MockTestAgent(id="builder_001", role=AgentRole.BUILDER)
    assert agent.state == AgentState.IDLE
    assert agent.current_task is None


def test_agent_assign_task():
    agent = MockTestAgent(id="builder_001", role=AgentRole.BUILDER)
    agent.assign_task("task_001")
    assert agent.state == AgentState.BUSY


def test_agent_complete_task():
    agent = MockTestAgent(id="builder_001", role=AgentRole.BUILDER)
    agent.assign_task("task_001")
    agent.complete_task()
    assert agent.state == AgentState.IDLE
    assert agent.tasks_completed == 1


def test_agent_get_status():
    agent = MockTestAgent(id="builder_001", role=AgentRole.BUILDER)
    status = agent.get_status()
    assert status["id"] == "builder_001"
    assert status["role"] == "builder"
    assert status["state"] == "idle"