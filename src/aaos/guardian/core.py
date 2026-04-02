# src/aaos/guardian/core.py
import asyncio
from typing import Optional
from datetime import datetime
import structlog

from aaos.config import get_settings
from aaos.services.resource_monitor import ResourceMonitor, ResourceStatus


logger = structlog.get_logger()


class Guardian:
    """守护者进程，监控主系统并在异常时介入"""

    def __init__(self, resource_monitor: Optional[ResourceMonitor] = None):
        self.settings = get_settings()
        self.resource_monitor = resource_monitor or ResourceMonitor()
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._heartbeat_missing: int = 0
        self._last_heartbeat: Optional[datetime] = None

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        self._running = True
        await self.resource_monitor.start()
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info("guardian_started")

    async def stop(self) -> None:
        self._running = False
        await self.resource_monitor.stop()
        if self._task:
            self._task.cancel()
        logger.info("guardian_stopped")

    async def _monitor_loop(self) -> None:
        while self._running:
            try:
                await self._check_system()
                await asyncio.sleep(self.settings.guardian_check_interval)
            except Exception as e:
                logger.error("guardian_error", error=str(e))

    async def _check_system(self) -> None:
        """检查系统状态"""
        status = await self.resource_monitor.get_status()

        if status["status"] == ResourceStatus.EMERGENCY:
            await self._handle_emergency(status)
        elif status["status"] == ResourceStatus.CRITICAL:
            await self._handle_critical(status)
        elif status["status"] == ResourceStatus.WARNING:
            await self._handle_warning(status)

        if self._heartbeat_missing >= 3:
            await self._handle_missing_heartbeat()

    async def _handle_warning(self, status: dict) -> None:
        logger.warning("guardian_warning", status=status)
        await self.resource_monitor._cleanup_memory()

    async def _handle_critical(self, status: dict) -> None:
        logger.error("guardian_critical", status=status)

    async def _handle_emergency(self, status: dict) -> None:
        logger.critical("guardian_emergency", status=status)

    async def _handle_missing_heartbeat(self) -> None:
        logger.critical("guardian_heartbeat_missing")

    def receive_heartbeat(self, heartbeat_data: dict) -> None:
        """接收心跳"""
        self._last_heartbeat = datetime.utcnow()
        self._heartbeat_missing = 0
        logger.debug("heartbeat_received")

    async def get_status(self) -> dict:
        return {
            "running": self._running,
            "last_heartbeat": (
                self._last_heartbeat.isoformat() if self._last_heartbeat else None
            ),
            "heartbeat_missing": self._heartbeat_missing,
            "resource_status": await self.resource_monitor.get_status(),
        }