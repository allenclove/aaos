# src/aaos/deployment/ssh_manager.py
"""SSH连接管理器 - 管理远程服务器连接"""
import asyncio
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
import structlog

try:
    import asyncssh
    HAS_ASYNCSSH = True
except ImportError:
    asyncssh = None  # type: ignore
    HAS_ASYNCSSH = False

from aaos.config import get_settings


logger = structlog.get_logger()


@dataclass
class SSHConnectionConfig:
    """SSH连接配置"""
    host: str
    port: int = 22
    username: str = "root"
    password: Optional[str] = None
    private_key_path: Optional[str] = None
    timeout: int = 30
    verify_host_key: bool = True  # 是否验证host key

    def to_connect_params(self) -> Dict[str, Any]:
        """转换为asyncssh连接参数"""
        params: Dict[str, Any] = {
            "host": self.host,
            "port": self.port,
            "username": self.username,
        }

        # Host key验证配置
        if self.verify_host_key and HAS_ASYNCSSH and asyncssh:
            try:
                # 尝试读取known_hosts文件
                params["known_hosts"] = asyncssh.read_known_hosts(
                    "~/.ssh/known_hosts"
                )
            except (OSError, ValueError):
                # 如果无法读取，接受新主机密钥
                params["known_hosts"] = asyncssh.read_known_hosts(
                    "~/.ssh/known_hosts", accept_new=True
                )
        else:
            # 仅用于测试环境，生产环境应启用验证
            params["known_hosts"] = None

        if self.password:
            params["password"] = self.password
        if self.private_key_path:
            params["client_keys"] = [self.private_key_path]
        return params


@dataclass
class SSHConnection:
    """SSH连接实例"""
    config: SSHConnectionConfig
    conn: Optional[Any] = None
    connected_at: Optional[datetime] = None
    last_activity: Optional[datetime] = None
    error_count: int = 0


class SSHManager:
    """
    SSH连接管理器

    职责：
    1. 管理多个SSH连接
    2. 连接池复用
    3. 自动重连
    4. 命令执行
    """

    MAX_CONNECTIONS = 10
    MAX_ERROR_COUNT = 3

    def __init__(self):
        self.settings = get_settings()
        self._connections: Dict[str, SSHConnection] = {}
        self._lock = asyncio.Lock()

    async def connect(self, server_id: str, config: SSHConnectionConfig) -> bool:
        """
        建立SSH连接

        Args:
            server_id: 服务器标识
            config: SSH配置

        Returns:
            是否连接成功
        """
        if not HAS_ASYNCSSH:
            logger.error("asyncssh_not_installed")
            raise RuntimeError("需要安装asyncssh: pip install asyncssh")

        async with self._lock:
            # 检查连接数限制
            if len(self._connections) >= self.MAX_CONNECTIONS:
                # 移除最旧的连接
                oldest_id = min(
                    self._connections.keys(),
                    key=lambda x: self._connections[x].last_activity or datetime.min
                )
                await self.disconnect(oldest_id)

            try:
                conn = await asyncio.wait_for(
                    asyncssh.connect(**config.to_connect_params()),
                    timeout=config.timeout
                )

                self._connections[server_id] = SSHConnection(
                    config=config,
                    conn=conn,
                    connected_at=datetime.utcnow(),
                    last_activity=datetime.utcnow(),
                )

                logger.info("ssh_connected", server_id=server_id, host=config.host)
                return True

            except asyncio.TimeoutError:
                logger.error("ssh_timeout", server_id=server_id, host=config.host)
                return False
            except Exception as e:
                logger.error("ssh_connect_failed", server_id=server_id, error=str(e))
                return False

    async def disconnect(self, server_id: str) -> bool:
        """断开SSH连接"""
        async with self._lock:
            if server_id not in self._connections:
                return True

            conn = self._connections[server_id]
            try:
                if conn.conn:
                    conn.conn.close()
                    await conn.conn.wait_closed()
            except Exception:
                pass

            del self._connections[server_id]
            logger.info("ssh_disconnected", server_id=server_id)
            return True

    async def execute(
        self,
        server_id: str,
        command: str,
        timeout: int = 60
    ) -> dict:
        """
        执行远程命令

        Args:
            server_id: 服务器标识
            command: 要执行的命令
            timeout: 超时时间（秒）

        Returns:
            执行结果
        """
        if server_id not in self._connections:
            return {
                "success": False,
                "error": f"未连接到服务器: {server_id}",
                "stdout": "",
                "stderr": "",
            }

        conn = self._connections[server_id]

        try:
            result = await asyncio.wait_for(
                conn.conn.run(command),
                timeout=timeout
            )

            conn.last_activity = datetime.utcnow()
            conn.error_count = 0

            return {
                "success": result.exit_status == 0,
                "exit_code": result.exit_status,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }

        except asyncio.TimeoutError:
            conn.error_count += 1
            logger.error("ssh_command_timeout", server_id=server_id, command=command[:50])
            return {
                "success": False,
                "error": f"命令超时 ({timeout}秒)",
                "stdout": "",
                "stderr": "",
            }
        except Exception as e:
            conn.error_count += 1
            logger.error("ssh_command_failed", server_id=server_id, error=str(e))

            # 错误次数过多则断开连接
            if conn.error_count >= self.MAX_ERROR_COUNT:
                await self.disconnect(server_id)

            return {
                "success": False,
                "error": str(e),
                "stdout": "",
                "stderr": "",
            }

    async def upload_file(
        self,
        server_id: str,
        local_path: str,
        remote_path: str
    ) -> dict:
        """上传文件到远程服务器"""
        if server_id not in self._connections:
            return {"success": False, "error": f"未连接到服务器: {server_id}"}

        conn = self._connections[server_id]

        try:
            async with conn.conn.start_sftp() as sftp:
                await sftp.put(local_path, remote_path)

            conn.last_activity = datetime.utcnow()
            logger.info("file_uploaded", server_id=server_id, remote_path=remote_path)

            return {"success": True, "remote_path": remote_path}

        except Exception as e:
            logger.error("file_upload_failed", server_id=server_id, error=str(e))
            return {"success": False, "error": str(e)}

    def get_connection_status(self, server_id: str) -> Optional[dict]:
        """获取连接状态"""
        if server_id not in self._connections:
            return None

        conn = self._connections[server_id]
        return {
            "server_id": server_id,
            "host": conn.config.host,
            "connected": conn.conn is not None,
            "connected_at": conn.connected_at.isoformat() if conn.connected_at else None,
            "last_activity": conn.last_activity.isoformat() if conn.last_activity else None,
            "error_count": conn.error_count,
        }

    def list_connections(self) -> list[str]:
        """列出所有连接"""
        return list(self._connections.keys())

    async def close_all(self) -> None:
        """关闭所有连接"""
        for server_id in list(self._connections.keys()):
            await self.disconnect(server_id)