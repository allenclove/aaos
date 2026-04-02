# tests/unit/test_main.py
"""测试主应用API"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.fixture
def mock_settings():
    """模拟配置"""
    mock = MagicMock()
    mock.anthropic_api_key = "test_key_for_testing"
    mock.guardian_enabled = False
    mock.deployment_mode = "standard"
    return mock


@pytest.fixture
def client(mock_settings):
    """创建测试客户端"""
    # 模拟整个lifespan中的初始化
    with patch("aaos.main.get_settings", return_value=mock_settings):
        with patch("aaos.main.DecisionBrain") as mock_brain_cls:
            with patch("aaos.main.ResourceMonitor") as mock_monitor_cls:
                with patch("aaos.main.Guardian") as mock_guardian_cls:
                    # 模拟实例方法
                    mock_monitor = MagicMock()
                    mock_monitor.start = AsyncMock()
                    mock_monitor.stop = AsyncMock()
                    mock_monitor.get_status = AsyncMock(return_value={})
                    mock_monitor_cls.return_value = mock_monitor

                    mock_brain = MagicMock()
                    mock_brain.get_status = MagicMock(return_value={"state": "idle"})
                    mock_brain.state = MagicMock(value="idle")
                    mock_brain.process_goal = AsyncMock()
                    mock_brain.handle_human_signal = AsyncMock(return_value={"success": True})
                    mock_brain.get_decision_history = MagicMock(return_value=[])
                    mock_brain_cls.return_value = mock_brain

                    from aaos.main import app
                    from fastapi.testclient import TestClient

                    with TestClient(app) as test_client:
                        yield test_client


def test_health_check(client):
    """测试健康检查"""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_brain_status(client):
    """测试大脑状态"""
    response = client.get("/brain/status")
    assert response.status_code == 200


def test_submit_goal(client):
    """测试提交目标"""
    response = client.post(
        "/brain/goal",
        json={"goal": "测试目标"}
    )
    assert response.status_code == 200


def test_send_signal_stop(client):
    """测试停止信号"""
    response = client.post(
        "/brain/signal",
        json={"type": "stop"}
    )
    assert response.status_code == 200


def test_send_signal_feedback(client):
    """测试反馈信号"""
    response = client.post(
        "/brain/signal",
        json={"type": "feedback", "content": "测试反馈"}
    )
    assert response.status_code == 200


def test_get_history(client):
    """测试获取历史"""
    response = client.get("/brain/history?limit=5")
    assert response.status_code == 200


def test_root_page(client):
    """测试根页面"""
    response = client.get("/")
    assert response.status_code == 200
    assert "AAOS Dashboard" in response.text


def test_list_servers(client):
    """测试服务器列表"""
    response = client.get("/deployment/servers")
    assert response.status_code == 200
    assert "servers" in response.json()