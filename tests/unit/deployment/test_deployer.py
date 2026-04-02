# tests/unit/deployment/test_deployer.py
"""测试部署执行器"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aaos.deployment.deployer import Deployer, DeployConfig, DeployState


@pytest.fixture
def deployer():
    return Deployer()


@pytest.fixture
def deploy_config():
    return DeployConfig(
        server_host="192.168.1.100",
        username="root",
        password="test123",
        deploy_path="/opt/aaos",
        app_name="aaos",
    )


def test_deployer_creation(deployer):
    assert deployer.state == DeployState.PENDING
    assert len(deployer._deploy_history) == 0


def test_deploy_config_defaults(deploy_config):
    assert deploy_config.server_port == 22
    assert deploy_config.deploy_path == "/opt/aaos"


@pytest.mark.asyncio
async def test_deploy_success(deployer, deploy_config):
    """测试成功部署"""
    with patch.object(deployer.ssh_manager, "connect", return_value=True):
        with patch.object(deployer.ssh_manager, "disconnect", return_value=True):
            with patch.object(deployer.ssh_manager, "execute") as mock_exec:
                # 模拟所有命令成功
                mock_exec.return_value = {"success": True, "stdout": "active", "stderr": ""}

                result = await deployer.deploy(deploy_config)

                assert result["success"]
                assert deployer.state == DeployState.SUCCESS


@pytest.mark.asyncio
async def test_deploy_ssh_failed(deployer, deploy_config):
    """测试SSH连接失败"""
    with patch.object(deployer.ssh_manager, "connect", return_value=False):
        result = await deployer.deploy(deploy_config)

        assert not result["success"]
        assert "SSH连接失败" in result["error"]
        assert deployer.state == DeployState.FAILED


@pytest.mark.asyncio
async def test_deploy_with_files(deployer, deploy_config):
    """测试带文件的部署"""
    files = {
        "/opt/aaos/app.py": b"print('hello')",
    }

    with patch.object(deployer.ssh_manager, "connect", return_value=True):
        with patch.object(deployer.ssh_manager, "disconnect", return_value=True):
            with patch.object(deployer.ssh_manager, "execute") as mock_exec:
                mock_exec.return_value = {"success": True, "stdout": "", "stderr": ""}

                result = await deployer.deploy(deploy_config, files=files)

                assert result["success"]


@pytest.mark.asyncio
async def test_get_server_status(deployer, deploy_config):
    """测试获取服务器状态"""
    with patch.object(deployer.ssh_manager, "connect", return_value=True):
        with patch.object(deployer.ssh_manager, "disconnect", return_value=True):
            with patch.object(deployer.ssh_manager, "execute") as mock_exec:
                mock_exec.return_value = {"success": True, "stdout": "test output"}

                status = await deployer.get_server_status(deploy_config)

                assert status["connected"]
                assert "info" in status


@pytest.mark.asyncio
async def test_get_server_status_failed(deployer, deploy_config):
    """测试获取服务器状态失败"""
    with patch.object(deployer.ssh_manager, "connect", return_value=False):
        status = await deployer.get_server_status(deploy_config)

        assert not status["connected"]


def test_deploy_history(deployer):
    """测试部署历史"""
    deployer._deploy_history = [
        {"deploy_id": "deploy_1", "success": True},
        {"deploy_id": "deploy_2", "success": False},
    ]

    history = deployer.get_deploy_history(limit=1)
    assert len(history) == 1
    assert history[0]["deploy_id"] == "deploy_2"


def test_deploy_history_limit(deployer):
    """测试部署历史限制"""
    for i in range(60):
        deployer._deploy_history.append({"deploy_id": f"deploy_{i}"})

    deployer._record_deploy("new", DeployConfig(server_host="test"), {"success": True})

    assert len(deployer._deploy_history) <= 50


def test_validate_path_valid():
    """测试有效路径验证"""
    from aaos.deployment.deployer import validate_path

    assert validate_path("/opt/aaos") == "/opt/aaos"
    assert validate_path("/home/user/app-backup") == "/home/user/app-backup"
    assert validate_path("/var/log/app_2024") == "/var/log/app_2024"


def test_validate_path_invalid():
    """测试无效路径验证"""
    from aaos.deployment.deployer import validate_path
    import pytest

    with pytest.raises(ValueError, match="Invalid path format"):
        validate_path("/opt/app; rm -rf /")

    with pytest.raises(ValueError, match="Invalid path format"):
        validate_path("/opt/app$(whoami)")


def test_validate_path_traversal():
    """测试路径遍历攻击检测"""
    from aaos.deployment.deployer import validate_path
    import pytest

    with pytest.raises(ValueError, match="Path traversal"):
        validate_path("/opt/../../../etc/passwd")