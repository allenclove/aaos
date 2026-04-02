# tests/unit/deployment/test_ssh_manager.py
"""测试SSH管理器"""
import pytest
from aaos.deployment.ssh_manager import SSHManager, SSHConnectionConfig, HAS_ASYNCSSH


@pytest.fixture
def ssh_manager():
    return SSHManager()


@pytest.fixture
def ssh_config():
    return SSHConnectionConfig(
        host="192.168.1.100",
        port=22,
        username="root",
        password="test123",
    )


def test_ssh_config_creation(ssh_config):
    assert ssh_config.host == "192.168.1.100"
    assert ssh_config.port == 22
    assert ssh_config.username == "root"


def test_ssh_config_to_params(ssh_config):
    params = ssh_config.to_connect_params()
    assert params["host"] == "192.168.1.100"
    assert params["username"] == "root"
    assert params["password"] == "test123"
    assert params["known_hosts"] is None


def test_ssh_manager_creation(ssh_manager):
    assert ssh_manager.MAX_CONNECTIONS == 10
    assert len(ssh_manager._connections) == 0


def test_list_connections_empty(ssh_manager):
    assert ssh_manager.list_connections() == []


def test_get_connection_status_not_found(ssh_manager):
    status = ssh_manager.get_connection_status("unknown")
    assert status is None


def test_asyncssh_available():
    """检查asyncssh是否可用"""
    # 这只是检查导入，不实际测试连接
    assert isinstance(HAS_ASYNCSSH, bool)


@pytest.mark.asyncio
async def test_connect_without_asyncssh(ssh_manager, ssh_config):
    """测试没有asyncssh时的错误"""
    if HAS_ASYNCSSH:
        pytest.skip("asyncssh已安装，跳过此测试")

    with pytest.raises(RuntimeError, match="需要安装asyncssh"):
        await ssh_manager.connect("test", ssh_config)


@pytest.mark.asyncio
async def test_execute_not_connected(ssh_manager):
    """测试未连接时执行命令"""
    result = await ssh_manager.execute("unknown", "ls")

    assert result["success"] is False
    assert "未连接" in result["error"]


@pytest.mark.asyncio
async def test_upload_file_not_connected(ssh_manager):
    """测试未连接时上传文件"""
    result = await ssh_manager.upload_file("unknown", "local.txt", "remote.txt")

    assert result["success"] is False
    assert "未连接" in result["error"]