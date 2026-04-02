# tests/unit/brain/test_decision_brain.py
"""测试决策大脑"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aaos.brain.decision_brain import DecisionBrain, BrainState


@pytest.fixture
def brain():
    return DecisionBrain()


def test_brain_creation(brain):
    assert brain.state == BrainState.IDLE
    assert brain._current_goal is None


def test_brain_get_status(brain):
    status = brain.get_status()
    assert status["state"] == "idle"
    assert status["pending_tasks"] == 0
    assert status["completed_tasks"] == 0


@pytest.mark.asyncio
async def test_process_simple_goal(brain):
    """测试简单目标处理"""
    goal = "创建一个测试文件"

    # 模拟三角验证
    with patch.object(brain.orchestrator, "submit_task", return_value="task_001"):
        with patch.object(
            brain.orchestrator,
            "get_verification_status",
            return_value={"state": "approved"}
        ):
            result = await brain.process_goal(goal)

            assert "success" in result
            assert result["total_tasks"] == 1


@pytest.mark.asyncio
async def test_process_complex_goal(brain):
    """测试复杂目标处理"""
    goal = "这是一个较长的复杂目标描述，需要多个步骤来完成整个任务流程，包括设计、实现和测试等多个阶段。"

    with patch.object(brain.orchestrator, "submit_task", return_value="task_001"):
        with patch.object(
            brain.orchestrator,
            "get_verification_status",
            return_value={"state": "approved"}
        ):
            result = await brain.process_goal(goal)

            assert "success" in result


@pytest.mark.asyncio
async def test_human_stop_signal(brain):
    """测试人类停止信号"""
    brain._sub_tasks = [{"task": "pending"}]

    result = await brain.handle_human_signal({"type": "stop"})

    assert result["success"]
    assert result["action"] == "stopped"
    assert len(brain._sub_tasks) == 0
    assert brain.state == BrainState.IDLE


@pytest.mark.asyncio
async def test_human_redirect_signal(brain):
    """测试人类重定向信号"""
    result = await brain.handle_human_signal({
        "type": "redirect",
        "content": "新目标"
    })

    assert result["success"]
    assert result["action"] == "redirected"


@pytest.mark.asyncio
async def test_human_feedback_signal(brain):
    """测试人类反馈信号"""
    result = await brain.handle_human_signal({
        "type": "feedback",
        "content": "这个做得不错"
    })

    assert result["success"]
    assert result["action"] == "feedback_recorded"


@pytest.mark.asyncio
async def test_unknown_signal(brain):
    """测试未知信号类型"""
    result = await brain.handle_human_signal({"type": "unknown"})

    assert not result["success"]
    assert "未知信号类型" in result["error"]


def test_decision_history(brain):
    """测试决策历史记录"""
    brain._decision_history = [
        {"goal": "任务1", "result_summary": {"success": True}},
        {"goal": "任务2", "result_summary": {"success": False}},
    ]

    history = brain.get_decision_history(limit=1)
    assert len(history) == 1
    assert history[0]["goal"] == "任务2"


def test_history_size_limit(brain):
    """测试历史记录大小限制"""
    # 添加超过100条记录
    for i in range(110):
        brain._decision_history.append({"goal": f"任务{i}"})

    brain._record_decision("新任务", {"success": True})

    assert len(brain._decision_history) <= 100


@pytest.mark.asyncio
async def test_human_intervention_callback(brain):
    """测试人类干预回调"""
    callback_called = []

    async def mock_callback(task):
        callback_called.append(task)
        return True

    brain.set_human_intervention_callback(mock_callback)
    brain._sub_tasks = [{"task_id": "test"}]

    result = await brain._check_human_intervention({"task_id": "test"})
    assert result is True
    assert len(callback_called) == 1