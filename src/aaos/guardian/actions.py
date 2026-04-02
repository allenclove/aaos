# src/aaos/guardian/actions.py
import asyncio
import subprocess
from typing import Optional
import structlog


logger = structlog.get_logger()


class GuardianActions:
    """守护者可执行的动作"""

    @staticmethod
    async def restart_service(service_name: str) -> bool:
        """重启服务"""
        try:
            result = subprocess.run(
                ["systemctl", "restart", service_name],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                logger.info("service_restarted", service=service_name)
                return True
            else:
                logger.error(
                    "service_restart_failed",
                    service=service_name,
                    error=result.stderr
                )
                return False
        except Exception as e:
            logger.error("service_restart_error", service=service_name, error=str(e))
            return False

    @staticmethod
    async def clear_cache() -> bool:
        """清理缓存"""
        try:
            import gc
            gc.collect()

            logger.info("cache_cleared")
            return True
        except Exception as e:
            logger.error("cache_clear_error", error=str(e))
            return False

    @staticmethod
    async def check_disk_space(path: str = "/") -> dict:
        """检查磁盘空间"""
        import shutil
        total, used, free = shutil.disk_usage(path)
        return {
            "total_gb": total // (1024**3),
            "used_gb": used // (1024**3),
            "free_gb": free // (1024**3),
            "percent": (used / total) * 100,
        }