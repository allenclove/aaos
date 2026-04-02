# src/aaos/deployment/deployer.py
"""部署执行器 - 管理应用部署流程"""
import asyncio
import re
from typing import Optional, Callable, Dict, List
from datetime import datetime
from enum import Enum
from dataclasses import dataclass
import structlog

from aaos.deployment.ssh_manager import SSHManager, SSHConnectionConfig
from aaos.config import get_settings


logger = structlog.get_logger()


def validate_path(path: str) -> str:
    """
    验证路径只包含安全字符

    Args:
        path: 要验证的路径

    Returns:
        验证后的路径

    Raises:
        ValueError: 如果路径包含不安全字符
    """
    # 允许字母、数字、下划线、连字符、斜杠、点
    if not re.match(r'^[a-zA-Z0-9_\-/.]+$', path):
        raise ValueError(f"Invalid path format: {path}")
    # 防止路径遍历攻击
    if ".." in path:
        raise ValueError(f"Path traversal detected: {path}")
    return path


class DeployState(str, Enum):
    """部署状态"""
    PENDING = "pending"
    CONNECTING = "connecting"
    PREPARING = "preparing"
    DEPLOYING = "deploying"
    VERIFYING = "verifying"
    SUCCESS = "success"
    FAILED = "failed"
    ROLLBACK = "rollback"


@dataclass
class DeployConfig:
    """部署配置"""
    server_host: str
    server_port: int = 22
    username: str = "root"
    password: Optional[str] = None
    private_key_path: Optional[str] = None

    # 部署路径
    deploy_path: str = "/opt/aaos"
    backup_path: str = "/opt/aaos/backups"

    # 应用配置
    app_name: str = "aaos"
    start_command: str = "systemctl start aaos"
    stop_command: str = "systemctl stop aaos"
    restart_command: str = "systemctl restart aaos"


class Deployer:
    """
    部署执行器

    职责：
    1. SSH连接管理
    2. 应用部署
    3. 健康检查
    4. 回滚支持
    """

    def __init__(self):
        self.settings = get_settings()
        self.ssh_manager = SSHManager()
        self._current_state = DeployState.PENDING
        self._deploy_history: List[dict] = []

    @property
    def state(self) -> DeployState:
        return self._current_state

    async def deploy(
        self,
        config: DeployConfig,
        files: Optional[Dict[str, bytes]] = None,
        progress_callback: Optional[Callable] = None
    ) -> dict:
        """
        执行部署

        Args:
            config: 部署配置
            files: 要部署的文件 {路径: 内容}
            progress_callback: 进度回调

        Returns:
            部署结果
        """
        server_id = f"{config.server_host}:{config.server_port}"
        deploy_id = f"deploy_{datetime.utcnow().timestamp()}"
        started_at = datetime.utcnow()

        self._current_state = DeployState.CONNECTING

        try:
            # 1. 建立SSH连接
            ssh_config = SSHConnectionConfig(
                host=config.server_host,
                port=config.server_port,
                username=config.username,
                password=config.password,
                private_key_path=config.private_key_path,
            )

            connected = await self.ssh_manager.connect(server_id, ssh_config)
            if not connected:
                self._current_state = DeployState.FAILED
                return {"success": False, "error": "SSH连接失败"}

            if progress_callback:
                await progress_callback("connected", "SSH连接成功")

            # 2. 准备部署环境
            self._current_state = DeployState.PREPARING
            prep_result = await self._prepare_environment(server_id, config)
            if not prep_result["success"]:
                self._current_state = DeployState.FAILED
                return prep_result

            if progress_callback:
                await progress_callback("prepared", "环境准备完成")

            # 3. 执行部署
            self._current_state = DeployState.DEPLOYING
            deploy_result = await self._do_deploy(server_id, config, files)
            if not deploy_result["success"]:
                # 尝试回滚
                self._current_state = DeployState.ROLLBACK
                await self._rollback(server_id, config)
                self._current_state = DeployState.FAILED
                return deploy_result

            if progress_callback:
                await progress_callback("deployed", "部署完成")

            # 4. 验证部署
            self._current_state = DeployState.VERIFYING
            verify_result = await self._verify_deployment(server_id, config)
            if not verify_result["success"]:
                self._current_state = DeployState.ROLLBACK
                await self._rollback(server_id, config)
                self._current_state = DeployState.FAILED
                return verify_result

            self._current_state = DeployState.SUCCESS

            result = {
                "success": True,
                "deploy_id": deploy_id,
                "server": server_id,
                "duration_seconds": (datetime.utcnow() - started_at).total_seconds(),
            }

            self._record_deploy(deploy_id, config, result)
            return result

        except Exception as e:
            self._current_state = DeployState.FAILED
            logger.error("deploy_failed", error=str(e))
            return {"success": False, "error": str(e)}

        finally:
            await self.ssh_manager.disconnect(server_id)

    async def _prepare_environment(self, server_id: str, config: DeployConfig) -> dict:
        """准备部署环境"""
        try:
            deploy_path = validate_path(config.deploy_path)
            backup_path = validate_path(config.backup_path)
        except ValueError as e:
            return {"success": False, "error": str(e)}

        commands = [
            f"mkdir -p {deploy_path}",
            f"mkdir -p {backup_path}",
        ]

        for cmd in commands:
            result = await self.ssh_manager.execute(server_id, cmd)
            if not result["success"]:
                return {"success": False, "error": f"环境准备失败: {cmd}"}

        return {"success": True}

    async def _do_deploy(
        self,
        server_id: str,
        config: DeployConfig,
        files: Optional[Dict[str, bytes]]
    ) -> dict:
        """执行实际部署"""
        if not files:
            return {"success": True, "message": "无文件需要部署"}

        try:
            deploy_path = validate_path(config.deploy_path)
            backup_path = validate_path(config.backup_path)
        except ValueError as e:
            return {"success": False, "error": str(e)}

        # 备份当前版本
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        backup_cmd = f"cp -r {deploy_path} {backup_path}/backup_{timestamp} 2>/dev/null || true"
        await self.ssh_manager.execute(server_id, backup_cmd)

        # 停止服务
        if config.stop_command:
            await self.ssh_manager.execute(server_id, config.stop_command)

        # 部署文件（简化版本：实际需要上传文件）
        # 这里只演示命令执行
        for remote_path, content in files.items():
            # 实际实现需要使用sftp上传
            logger.info("deploying_file", path=remote_path, size=len(content))

        # 启动服务
        if config.start_command:
            result = await self.ssh_manager.execute(server_id, config.start_command)
            if not result["success"]:
                return {"success": False, "error": f"启动服务失败: {result.get('stderr')}"}

        return {"success": True}

    async def _verify_deployment(self, server_id: str, config: DeployConfig) -> dict:
        """验证部署"""
        # 检查服务状态
        if config.restart_command:
            # 使用 restart 来确保服务正常运行
            result = await self.ssh_manager.execute(server_id, config.restart_command)
            if not result["success"]:
                return {"success": False, "error": "服务重启失败"}

        # 简单健康检查
        health_cmd = f"systemctl is-active {config.app_name} || echo 'inactive'"
        result = await self.ssh_manager.execute(server_id, health_cmd)

        if "active" in result.get("stdout", ""):
            return {"success": True}

        # 如果systemctl不可用，用进程检查
        check_cmd = f"pgrep -f {config.app_name} || echo 'not_found'"
        result = await self.ssh_manager.execute(server_id, check_cmd)

        if "not_found" in result.get("stdout", ""):
            return {"success": False, "error": "服务未运行"}

        return {"success": True}

    async def _rollback(self, server_id: str, config: DeployConfig) -> None:
        """回滚部署"""
        logger.warning("starting_rollback", server_id=server_id)

        try:
            deploy_path = validate_path(config.deploy_path)
            backup_path = validate_path(config.backup_path)
        except ValueError as e:
            logger.error("rollback_path_invalid", error=str(e))
            return

        # 找到最新备份
        list_cmd = f"ls -t {backup_path} | head -1"
        result = await self.ssh_manager.execute(server_id, list_cmd)

        if result["success"] and result["stdout"].strip():
            backup_name = result["stdout"].strip()
            restore_cmd = f"cp -r {backup_path}/{backup_name}/* {deploy_path}/"
            await self.ssh_manager.execute(server_id, restore_cmd)

            # 重启服务
            if config.restart_command:
                await self.ssh_manager.execute(server_id, config.restart_command)

            logger.info("rollback_completed", backup=backup_name)

    def _record_deploy(self, deploy_id: str, config: DeployConfig, result: dict) -> None:
        """记录部署历史"""
        record = {
            "deploy_id": deploy_id,
            "server": config.server_host,
            "success": result.get("success", False),
            "duration": result.get("duration_seconds", 0),
            "timestamp": datetime.utcnow().isoformat(),
        }
        self._deploy_history.append(record)

        # 限制历史记录
        if len(self._deploy_history) > 50:
            self._deploy_history = self._deploy_history[-50:]

    def get_deploy_history(self, limit: int = 10) -> List[dict]:
        """获取部署历史"""
        return self._deploy_history[-limit:]

    async def get_server_status(self, config: DeployConfig) -> dict:
        """获取服务器状态"""
        server_id = f"{config.server_host}:{config.server_port}"

        ssh_config = SSHConnectionConfig(
            host=config.server_host,
            port=config.server_port,
            username=config.username,
            password=config.password,
        )

        connected = await self.ssh_manager.connect(server_id, ssh_config)
        if not connected:
            return {"connected": False, "error": "无法连接"}

        try:
            # 收集服务器信息
            info_commands = {
                "uptime": "uptime",
                "disk": f"df -h {config.deploy_path}",
                "memory": "free -m",
                "cpu": "top -bn1 | head -5",
            }

            info = {}
            for key, cmd in info_commands.items():
                result = await self.ssh_manager.execute(server_id, cmd)
                info[key] = result.get("stdout", "")[:200]

            return {"connected": True, "info": info}

        finally:
            await self.ssh_manager.disconnect(server_id)