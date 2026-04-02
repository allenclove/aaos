# tests/unit/agents/test_concrete.py
"""测试具体Agent实现"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aaos.agents.concrete import BuilderAgent, AuditorAgent, JudgeAgent, create_agent_pool
from aaos.agents.base import AgentRole, AgentState


@pytest.fixture
def mock_anthropic():
    """模拟Anthropic API"""
    with patch("aaos.agents.concrete._create_client") as mock:
        client = MagicMock()
        response = MagicMock()
        response.content = [MagicMock(text="执行结果文本")]
        response.usage = MagicMock(input_tokens=100, output_tokens=200)
        client.messages.create = AsyncMock(return_value=response)
        mock.return_value = client
        yield mock


@pytest.fixture
def builder():
    return BuilderAgent()


@pytest.fixture
def auditor():
    return AuditorAgent()


@pytest.fixture
def judge():
    return JudgeAgent()


def test_builder_creation(builder):
    assert builder.role == AgentRole.BUILDER
    assert builder.state == AgentState.IDLE
    assert builder.id == "builder_001"


def test_auditor_creation(auditor):
    assert auditor.role == AgentRole.AUDITOR
    assert auditor.state == AgentState.IDLE
    assert auditor.id == "auditor_001"


def test_judge_creation(judge):
    assert judge.role == AgentRole.JUDGE
    assert judge.state == AgentState.IDLE
    assert judge.id == "judge_001"


@pytest.mark.asyncio
async def test_builder_execute(builder, mock_anthropic):
    builder.assign_task("task_001")
    result = await builder.execute({"description": "创建一个测试文件"})

    assert result["success"]
    assert "result" in result
    assert "execution_log" in result
    builder.complete_task()
    assert builder.state == AgentState.IDLE


@pytest.mark.asyncio
async def test_auditor_execute(auditor, mock_anthropic):
    auditor.assign_task("task_001")
    result = await auditor.execute({"deliverable": "测试交付物"})

    assert result["success"]
    assert "verification_report" in result
    auditor.complete_task()
    assert auditor.state == AgentState.IDLE


@pytest.mark.asyncio
async def test_judge_execute(judge, mock_anthropic):
    judge.assign_task("task_001")
    message = {
        "deliverable": "测试交付物",
        "verification_report": {"issues": []},
        "execution_log": [{"step": 1}],
    }
    result = await judge.execute(message)

    assert result["success"]
    assert "decision" in result
    judge.complete_task()
    assert judge.state == AgentState.IDLE


def test_create_agent_pool():
    pool = create_agent_pool()

    assert AgentRole.BUILDER in pool
    assert AgentRole.AUDITOR in pool
    assert AgentRole.JUDGE in pool

    assert pool[AgentRole.BUILDER].role == AgentRole.BUILDER
    assert pool[AgentRole.AUDITOR].role == AgentRole.AUDITOR
    assert pool[AgentRole.JUDGE].role == AgentRole.JUDGE


@pytest.mark.asyncio
async def test_builder_error_handling(builder):
    builder.assign_task("task_001")

    # 模拟API错误
    with patch.object(builder, "_get_client") as mock_client:
        client = MagicMock()
        client.messages.create = AsyncMock(side_effect=Exception("API错误"))
        mock_client.return_value = client

        result = await builder.execute({"description": "测试"})

        assert not result["success"]
        assert "error" in result
        assert builder.state == AgentState.ERROR


# 解析方法测试
def test_judge_parse_decision_approved():
    judge = JudgeAgent()
    result = judge._parse_decision("验证质量合格，通过，85分")
    assert result["decision"] == "approved"
    assert result["quality_score"] == 85


def test_judge_parse_decision_rejected():
    judge = JudgeAgent()
    result = judge._parse_decision("验证质量不合格，驳回")
    assert result["decision"] == "rejected"


def test_judge_parse_decision_needs_reverification():
    judge = JudgeAgent()
    result = judge._parse_decision("需要补充验证")
    assert result["decision"] == "needs_reverification"


def test_auditor_extract_issues():
    auditor = AuditorAgent()
    # 无问题情况
    issues = auditor._extract_issues("检查完成，无问题发现")
    assert len(issues) == 1
    assert issues[0]["level"] == "WARNING"


def test_api_key_validation():
    """测试API密钥验证"""
    from aaos.agents.concrete import _create_client

    # 空密钥应抛出错误
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        _create_client("")