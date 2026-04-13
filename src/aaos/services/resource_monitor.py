# src/aaos/services/resource_monitor.py
import asyncio
from typing import Dict, Optional
import structlog
from datetime import datetime

from aaos.config import get_settings
from aaos.utils.system_info import (
    get_memory_info,
    get_disk_info,
    get_cpu_info,
    get_temperature,
    get_process_memory,
)


logger = structlog.get_logger()


class ResourceStatus:
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"
    EMERGENCY = "emergency"


class ResourceMonitor:
    """资源监控器，支持树莓派特有的温度和SD卡监控"""

    def __init__(self):
        self.settings = get_settings()
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._status = ResourceStatus.NORMAL
        self._last_check: Optional[datetime] = None

    async def start(self) -> None:
        """启动监控"""
        self._running = True
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info("resource_monitor_started")

    async def stop(self) -> None:
        """停止监控"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("resource_monitor_stopped")

    async def _monitor_loop(self) -> None:
        """监控循环"""
        while self._running:
            try:
                await self._check_resources()
                await asyncio.sleep(self.settings.guardian_check_interval)
            except Exception as e:
                logger.error("monitor_error", error=str(e))
                await asyncio.sleep(10)

    async def _check_resources(self) -> None:
        """检查所有资源"""
        self._last_check = datetime.utcnow()

        mem_info = self.get_memory_info()
        if mem_info["percent"] >= self.settings.memory_emergency_percent:
            self._status = ResourceStatus.EMERGENCY
            await self._handle_emergency("memory", mem_info)
        elif mem_info["percent"] >= self.settings.memory_critical_percent:
            self._status = ResourceStatus.CRITICAL
            await self._handle_critical("memory", mem_info)
        elif mem_info["percent"] >= self.settings.memory_warning_percent:
            self._status = ResourceStatus.WARNING
            await self._handle_warning("memory", mem_info)

        disk_info = self.get_disk_info()
        if disk_info["percent"] >= self.settings.disk_critical_percent:
            await self._handle_critical("disk", disk_info)
        elif disk_info["percent"] >= self.settings.disk_warning_percent:
            await self._handle_warning("disk", disk_info)

        temp = get_temperature()
        if temp and temp >= self.settings.temp_critical:
            await self._handle_critical("temperature", {"temp": temp})
        elif temp and temp >= self.settings.temp_warning:
            await self._handle_warning("temperature", {"temp": temp})

    async def _handle_warning(self, resource: str, info: Dict) -> None:
        logger.warning("resource_warning", resource=resource, info=info)
        if resource == "memory":
            await self._cleanup_memory()
        elif resource == "disk":
            await self._cleanup_disk()

    async def _handle_critical(self, resource: str, info: Dict) -> None:
        logger.error("resource_critical", resource=resource, info=info)

    async def _handle_emergency(self, resource: str, info: Dict) -> None:
        logger.critical("resource_emergency", resource=resource, info=info)

    async def _cleanup_memory(self) -> None:
        logger.info("cleanup_memory_started")
        import gc
        gc.collect()

    async def _cleanup_disk(self) -> None:
        logger.info("cleanup_disk_started")

    async def handle_warning(self) -> None:
        """处理警告级别资源问题（公开接口）"""
        await self._cleanup_memory()

    def get_memory_info(self) -> Dict:
        return get_memory_info()

    def get_disk_info(self, path: str = "/") -> Dict:
        return get_disk_info(path)

    def get_cpu_info(self) -> Dict:
        return get_cpu_info()

    def get_temperature(self) -> Optional[float]:
        return get_temperature()

    def get_process_memory(self) -> int:
        return get_process_memory()

    def check_memory_threshold(self, threshold: float) -> bool:
        return self.get_memory_info()["percent"] >= threshold

    async def get_status(self) -> Dict:
        mem = self.get_memory_info()
        disk = self.get_disk_info()
        return {
            "status": self._status,
            "last_check": (
                self._last_check.isoformat() if self._last_check else None
            ),
            "memory_percent": mem["percent"],
            "memory_gb": mem["used_gb"],
            "disk_percent": disk["percent"],
            "disk_gb": disk["used_gb"],
            "cpu_percent": self.get_cpu_info()["percent"],
            "temperature": self.get_temperature(),
            "process_memory_mb": round(self.get_process_memory() / (1024**2), 2),
        }