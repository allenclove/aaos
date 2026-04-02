# tests/unit/core/test_triangle_verification.py
"""测试三角验证流程"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aaos.core.triangle_verification import (
    TriangleVerification,
    TriangleVerificationOrchestrator,
    VerificationState,
)
from aaos.agents.concrete import BuilderAgent, AuditorAgent, JudgeAgent
from aaos.agents.base import AgentState


@pytest.fixture
def mock_agents():
    """创建模拟的Agent"""
    builder = BuilderAgent()
    auditor = AuditorAgent()
    judge = JudgeAgent()

    # 模拟API响应
    with patch.object(builder, "_get_client") as mock_builder_client:
        client = MagicMock()
        response = MagicMock()
        response.content = [MagicMock(text="构建完成")]
        response.usage = MagicMock(input_tokens=100, output_tokens=200)
        client.messages.create = AsyncMock(return_value=response)
        mock_builder_client.return_value = client

        with patch.object(auditor, "_get_client") as mock_auditor_client:
            client = MagicMock()
            response = MagicMock()
            response.content = [MagicMock(text="验证合格")]
            client.messages.create = AsyncMock(return_value=response)
            mock_auditor_client.return_value = client

            with patch.object(judge, "_get_client") as mock_judge_client:
                client = MagicMock()
                response = MagicMock()
                response.content = [MagicMock(text="裁决：合格，85分")]
                client.messages.create = AsyncMock(return_value=response)
                mock_judge_client.return_value = client

                yield builder, auditor, judge


@pytest.fixture
def verification(mock_agents):
    builder, auditor, judge = mock_agents
    return TriangleVerification(builder, auditor, judge)


def test_verification_creation(verification):
    assert verification.state == VerificationState.PENDING
    assert verification._iteration_count == 0


def test_verification_get_status(verification):
    status = verification.get_status()
    assert "state" in status
    assert "iteration_count" in status
    assert status["state"] == "pending"


@pytest.mark.asyncio
async def test_verification_run_approved(verification):
    """测试完整验证流程 - 通过"""
    task = {
        "task_id": "test_001",
        "description": "创建测试文件",
    }

    result = await verification.run_verification(task)

    # 验证流程完成
    assert verification.state == VerificationState.APPROVED
    assert result["success"]
    assert result["task_id"] == "test_001"
    assert len(result["history"]) > 0


@pytest.mark.asyncio
async def test_verification_builder_failure(verification):
    """测试Builder失败情况"""
    builder, auditor, judge = verification.builder, verification.auditor, verification.judge

    # 模拟Builder失败
    with patch.object(builder, "_get_client") as mock_client:
        client = MagicMock()
        client.messages.create = AsyncMock(side_effect=Exception("API错误"))
        mock_client.return_value = client

        task = {"task_id": "test_002", "description": "测试"}

        result = await verification.run_verification(task)

        assert verification.state == VerificationState.FAILED
        assert not result["success"]


@pytest.mark.asyncio
async def test_verification_max_iterations(verification):
    """测试达到最大迭代次数"""
    # 模Judge总是要求重新验证
    judge = verification.judge
    with patch.object(judge, "_get_client") as mock_client:
        client = MagicMock()
        response = MagicMock()
        response.content = [MagicMock(text="裁决：补充验证")]
        response.usage = MagicMock(input_tokens=100, output_tokens=100)
        client.messages.create = AsyncMock(return_value=response)
        mock_client.return_value = client

        task = {"task_id": "test_003", "description": "测试"}

        result = await verification.run_verification(task)

        # 达到最大迭代次数
        assert verification.state == VerificationState.FAILED
        assert verification._iteration_count == 3


def test_orchestrator_creation():
    orchestrator = TriangleVerificationOrchestrator()
    assert orchestrator.agent_pool is not None


@pytest.mark.asyncio
async def test_orchestrator_submit_task():
    """测试编排器提交任务"""
    orchestrator = TriangleVerificationOrchestrator()

    # 模拟Agent API
    with patch("aaos.agents.concrete.AsyncAnthropic") as mock_anthropic:
        client = MagicMock()
        response = MagicMock()
        response.content = [MagicMock(text="完成")]
        response.usage = MagicMock(input_tokens=100, output_tokens=200)
        client.messages.create = AsyncMock(return_value=response)
        mock_anthropic.return_value = client

        task = {"task_id": "orch_test_001", "description": "编排测试"}

        task_id = await orchestrator.submit_task(task)

        assert task_id == "orch_test_001"
        status = await orchestrator.get_verification_status(task_id)
        assert status is not None